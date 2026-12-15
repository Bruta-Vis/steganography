from PIL import Image
import numpy as np
import struct
from pathlib import Path

MAGIC = b"STEG1"  # 5 bytes
HEADER_FMT = ">I"  # 4-byte big-endian length
HEADER_LEN = len(MAGIC) + struct.calcsize(HEADER_FMT)


class StegoError(Exception):
    pass


class InsufficientCapacityError(StegoError):
    pass


def _bytes_to_bits(data: bytes):
    for b in data:
        for i in range(8):
            yield (b >> (7 - i)) & 1


def _bits_to_bytes(bits_iter, n_bytes: int) -> bytes:
    out = bytearray()
    val = 0
    count = 0
    for bit in bits_iter:
        val = (val << 1) | (bit & 1)
        count += 1
        if count == 8:
            out.append(val)
            if len(out) == n_bytes:
                return bytes(out)
            val = 0
            count = 0
    raise ValueError("Not enough bits to reconstruct bytes")


def _usable_channels(img: Image.Image, use_alpha: bool = False) -> int:
    if img.mode == "P":
        raise StegoError("Palette mode images are not supported for LSB embedding")
    bands = img.getbands()
    usable = len(bands)
    if not use_alpha and "A" in bands and usable > 1:
        usable -= 1
    return usable


def _embeddable_channel_indices(
    img: Image.Image, arr: np.ndarray, use_alpha: bool = False
) -> np.ndarray:
    bands = img.getbands()
    n_bands = len(bands)
    n_pixels = arr.shape[0] * arr.shape[1]
    if use_alpha or "A" not in bands or n_bands == 1:
        return np.arange(n_pixels * n_bands)

    alpha_idx = bands.index("A")
    channel_offsets = np.arange(n_bands)
    usable_offsets = channel_offsets[channel_offsets != alpha_idx]
    pixel_bases = np.arange(n_pixels)[:, None] * n_bands
    return (pixel_bases + usable_offsets[None, :]).reshape(-1)


def capacity_bytes(
    image: Image.Image, bits_per_channel: int = 1, use_alpha: bool = False
) -> int:
    usable_channels = _usable_channels(image, use_alpha=use_alpha)
    total_capacity_bits = (
        image.width * image.height * usable_channels * bits_per_channel
    )
    total_capacity_bytes = total_capacity_bits // 8
    return total_capacity_bytes - HEADER_LEN


def check_capacity(
    image: Image.Image,
    payload_len: int,
    header_len: int = HEADER_LEN,
    bits_per_channel: int = 1,
    use_alpha: bool = False,
):
    usable_channels = _usable_channels(image, use_alpha=use_alpha)
    total_capacity_bits = (
        image.width * image.height * usable_channels * bits_per_channel
    )
    total_capacity_bytes = total_capacity_bits // 8
    if total_capacity_bytes < header_len:
        raise InsufficientCapacityError(
            "header needs {} bytes but cover holds {}".format(
                header_len, total_capacity_bytes
            )
        )
    available_for_payload = total_capacity_bytes - header_len
    if payload_len > available_for_payload:
        raise InsufficientCapacityError(
            "payload needs {} bytes but cover holds {}".format(
                payload_len, available_for_payload
            )
        )


def _flatten_pixels(img: Image.Image) -> np.ndarray:
    _usable_channels(img, use_alpha=False)
    arr = np.array(img, dtype=np.uint8)
    flat = arr.reshape(-1)  # Flatten all channels
    return arr, flat


def hide(cover_path: str, payload_path: str, out_path: str):
    with Image.open(cover_path) as img:
        payload = Path(payload_path).read_bytes()
        header = MAGIC + struct.pack(HEADER_FMT, len(payload))
        data = header + payload
        check_capacity(img, payload_len=len(payload), header_len=HEADER_LEN)

        arr, flat = _flatten_pixels(img)
        embeddable_indices = _embeddable_channel_indices(img, arr, use_alpha=False)
        needed_bits = len(data) * 8

        # Embed: clear LSB then set with data bits
        bits = _bytes_to_bits(data)
        mod = flat.copy()
        for i, bit in zip(embeddable_indices[:needed_bits], bits):
            mod[i] = (mod[i] & 0xFE) | bit

        # Put modified bytes back and save lossless
        stego = mod.reshape(arr.shape).astype(np.uint8)
        Image.fromarray(stego).save(out_path, format="PNG", optimize=False)
        print("Embedded {} bytes into {}".format(len(payload), out_path))


def extract(stego_path: str, out_path: str):
    with Image.open(stego_path) as img:
        arr, flat = _flatten_pixels(img)
        embeddable_indices = _embeddable_channel_indices(img, arr, use_alpha=False)

        # Read header first
        header_bits_len = HEADER_LEN * 8
        header_bits = (flat[i] & 1 for i in embeddable_indices[:header_bits_len])
        header = _bits_to_bytes(header_bits, HEADER_LEN)
        magic, length = header[:5], struct.unpack(HEADER_FMT, header[5:])[0]
        if magic != MAGIC:
            raise ValueError("Magic header not found: not a valid stego file")

        total_bits = header_bits_len + length * 8
        if total_bits > embeddable_indices.size:
            raise ValueError("Corrupted or truncated stego image (not enough bits).")

        payload_bits = (
            flat[i] & 1 for i in embeddable_indices[header_bits_len:total_bits]
        )
        payload = _bits_to_bytes(payload_bits, length)
        Path(out_path).write_bytes(payload)
        print("Extracted {} bytes to {}".format(length, out_path))


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Simple PNG LSB steganography")
    sub = p.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("hide", help="Hide payload in cover image")
    h.add_argument("cover")
    h.add_argument("payload")
    h.add_argument("out_png")

    x = sub.add_parser("extract", help="Extract payload from stego image")
    x.add_argument("stego_png")
    x.add_argument("out_file")

    args = p.parse_args()
    if args.cmd == "hide":
        hide(args.cover, args.payload, args.out_png)
    else:
        extract(args.stego_png, args.out_file)
