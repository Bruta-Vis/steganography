"""LSB steganography for lossless images.

Hides a byte payload in the least-significant bits of an image's color
channels. Every embedded blob is prefixed with a fixed header
(magic + format version + payload length) so extraction reads exactly the
right number of bits instead of guessing, and embedding refuses up front
when the payload will not fit.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
from PIL import Image

# --- On-image format -------------------------------------------------------
MAGIC = b"STEG"                   # 4-byte marker identifying our payloads
FORMAT_VERSION = 1                # bump when the on-image layout changes
MAX_PAYLOAD = 0xFFFFFFFF          # ceiling of the uint32 length field (4294967295)
_HEADER = struct.Struct(">4sBI")  # magic (4s) | version (B) | length (I, uint32)
HEADER_LEN = _HEADER.size         # 9 bytes

__all__ = [
    "MAGIC",
    "FORMAT_VERSION",
    "MAX_PAYLOAD",
    "HEADER_LEN",
    "StegoError",
    "InsufficientCapacityError",
    "PayloadTooLargeError",
    "UnsupportedVersionError",
    "InvalidStegoError",
    "ImageTooSmallError",
    "InvalidHeaderError",
    "TruncatedPayloadError",
    "IntegrityError",
    "capacity_bytes",
    "check_capacity",
    "hide",
    "extract",
    "main",
]


# --- Errors ----------------------------------------------------------------
class StegoError(Exception):
    """Base class for all steganography errors."""


# -- embedding-side ---------------------------------------------------------
class InsufficientCapacityError(StegoError):
    """The cover image cannot hold the header plus payload (embedding)."""


class PayloadTooLargeError(StegoError):
    """The payload is longer than the header's length field can encode (embedding)."""


# -- extraction-side --------------------------------------------------------
class UnsupportedVersionError(StegoError):
    """A valid header with a format version this build does not support.

    Deliberately *not* an ``InvalidStegoError``: the image is well-formed, just
    newer than this build. Catch it alongside ``InvalidStegoError`` if you want
    "any extraction failure".
    """


class InvalidStegoError(StegoError):
    """A malformed, incomplete, or unauthenticated stego image (extraction).

    Covers the structural failures below (bad header, image too small,
    truncated payload) and, once the authentication layer lands, integrity
    failures. It does *not* include :class:`UnsupportedVersionError`, which is
    a well-formed image in a newer format. To catch *every* extraction failure,
    catch both ``InvalidStegoError`` and ``UnsupportedVersionError``; catch a
    specific subclass below to tell the structural failures apart.
    """


class ImageTooSmallError(InvalidStegoError):
    """The image cannot even contain a full stego header."""


class InvalidHeaderError(InvalidStegoError):
    """No valid stego header was found (the magic marker did not match)."""


class TruncatedPayloadError(InvalidStegoError):
    """The header parsed, but the declared payload does not fit the image."""


class IntegrityError(InvalidStegoError):
    """Authentication failed: wrong key, or the stego image was altered.

    Reserved for the authenticated-encryption layer (issue 9). It is raised
    with no detail about *why* verification failed, so it cannot serve as a
    distinguishing oracle for an attacker.
    """


# --- Channel selection -----------------------------------------------------
def _usable_channels(img: Image.Image, use_alpha: bool = False) -> int:
    """Number of color channels we will actually write LSBs into."""
    if img.mode == "P":
        raise StegoError("palette-mode (P) images are unsupported; convert to RGB first")
    bands = img.getbands()
    usable = len(bands)
    if not use_alpha and "A" in bands and usable > 1:
        usable -= 1  # leave the alpha channel untouched by default
    return usable


def _embeddable_indices(
        img: Image.Image, arr: np.ndarray, use_alpha: bool = False
) -> np.ndarray:
    """Flat indices (into ``arr.reshape(-1)``) of every writable channel byte."""
    bands = img.getbands()
    n_bands = len(bands)
    n_pixels = arr.shape[0] * arr.shape[1]
    if use_alpha or "A" not in bands or n_bands == 1:
        return np.arange(n_pixels * n_bands)
    alpha_idx = bands.index("A")
    offsets = np.arange(n_bands)
    usable = offsets[offsets != alpha_idx]
    bases = np.arange(n_pixels)[:, None] * n_bands
    return (bases + usable[None, :]).reshape(-1)


# --- Capacity --------------------------------------------------------------
def capacity_bytes(
        image: Image.Image, bits_per_channel: int = 1, use_alpha: bool = False
) -> int:
    """Payload bytes the image can hold after reserving the header.

    Never returns a negative value: an image too small for even the header
    reports ``0``.
    """
    channels = _usable_channels(image, use_alpha=use_alpha)
    total = (image.width * image.height * channels * bits_per_channel) // 8
    return max(0, total - HEADER_LEN)


def check_capacity(
        image: Image.Image,
        payload_len: int,
        header_len: int = HEADER_LEN,
        bits_per_channel: int = 1,
        use_alpha: bool = False,
) -> None:
    """Raise :class:`InsufficientCapacityError` if header + payload will not fit."""
    channels = _usable_channels(image, use_alpha=use_alpha)
    total = (image.width * image.height * channels * bits_per_channel) // 8
    if total < header_len:
        raise InsufficientCapacityError(
            "header needs {} bytes but cover holds {}".format(header_len, total)
        )
    available = total - header_len
    if payload_len > available:
        raise InsufficientCapacityError(
            "payload needs {} bytes but cover holds {}".format(payload_len, available)
        )


# --- Pixel I/O -------------------------------------------------------------
def _load(img: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return the image as a uint8 array and a flat view of it."""
    _usable_channels(img, use_alpha=False)  # validates the mode early
    arr = np.array(img, dtype=np.uint8)
    return arr, arr.reshape(-1)


# --- Public API ------------------------------------------------------------
def hide(cover_path: str, payload_path: str, out_path: str) -> int:
    """Embed ``payload_path`` into ``cover_path`` and write a PNG to ``out_path``.

    Returns the number of payload bytes embedded.
    """
    with Image.open(cover_path) as img:
        payload = Path(payload_path).read_bytes()
        payload_len = len(payload)
        if payload_len > MAX_PAYLOAD:
            raise PayloadTooLargeError(
                "payload too large ({} bytes); max supported is {}".format(
                    payload_len, MAX_PAYLOAD
                )
            )
        check_capacity(img, payload_len=payload_len)

        header = _HEADER.pack(MAGIC, FORMAT_VERSION, payload_len)
        data = header + payload

        arr, flat = _load(img)
        indices = _embeddable_indices(img, arr)
        bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8))  # MSB-first
        target = indices[: bits.size]

        mod = flat.copy()
        mod[target] = ((mod[target] & 0xFE) | bits).astype(np.uint8)
        Image.fromarray(mod.reshape(arr.shape)).save(out_path, format="PNG")
        return payload_len


def extract(stego_path: str, out_path: str) -> int:
    """Recover a hidden payload from ``stego_path`` and write it to ``out_path``.

    Returns the number of payload bytes recovered. Every failure raises a
    specific :class:`InvalidStegoError` subclass (or
    :class:`UnsupportedVersionError`) rather than writing junk output.
    """
    with Image.open(stego_path) as img:
        arr, flat = _load(img)
        indices = _embeddable_indices(img, arr)

        header_bits = HEADER_LEN * 8
        if indices.size < header_bits:
            raise ImageTooSmallError(
                "image holds {} usable bits but the header needs {}".format(
                    indices.size, header_bits
                )
            )

        header = np.packbits(flat[indices[:header_bits]] & 1).tobytes()
        magic, version, length = _HEADER.unpack(header)
        if magic != MAGIC:
            raise InvalidHeaderError("no valid stego header: magic marker not found")
        if version != FORMAT_VERSION:
            raise UnsupportedVersionError(
                "unsupported stego format version {} (this build supports {})".format(
                    version, FORMAT_VERSION
                )
            )

        total_bits = header_bits + length * 8
        if total_bits > indices.size:
            raise TruncatedPayloadError(
                "declared payload length ({} bytes) exceeds image capacity".format(length)
            )

        payload = np.packbits(flat[indices[header_bits:total_bits]] & 1).tobytes()

        # Issue 9: once payloads are authenticated, verify the AEAD tag HERE and
        # raise IntegrityError before writing — never emit unverified plaintext.

        Path(out_path).write_bytes(payload)
        return length


# --- CLI -------------------------------------------------------------------
def _build_parser():
    import argparse

    p = argparse.ArgumentParser(prog="stego", description="PNG LSB steganography")
    sub = p.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("hide", help="hide a payload file in a cover image")
    h.add_argument("cover")
    h.add_argument("payload")
    h.add_argument("out_png")

    x = sub.add_parser("extract", help="extract a payload from a stego image")
    x.add_argument("stego_png")
    x.add_argument("out_file")
    return p


def main(argv=None) -> None:
    args = _build_parser().parse_args(argv)
    if args.cmd == "hide":
        n = hide(args.cover, args.payload, args.out_png)
        print("Embedded {} bytes into {}".format(n, args.out_png))
    else:
        n = extract(args.stego_png, args.out_file)
        print("Extracted {} bytes to {}".format(n, args.out_file))


if __name__ == "__main__":
    main()