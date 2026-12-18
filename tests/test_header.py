import os
import tempfile
import unittest

import numpy as np
from PIL import Image

import stego.image_lsb as m
from stego.image_lsb import (
    FORMAT_VERSION,
    HEADER_LEN,
    MAGIC,
    ImageTooSmallError,
    InvalidHeaderError,
    TruncatedPayloadError,
    UnsupportedVersionError,
    extract,
    hide,
)


def _write(path, data):
    with open(path, "wb") as f:
        f.write(data)


class HeaderTests(unittest.TestCase):
    def _round_trip(self, mode, size, payload):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            payload_path = os.path.join(tmp, "payload.bin")
            out_path = os.path.join(tmp, "out.bin")

            Image.new(mode, size, color=0 if mode == "L" else None).save(cover_path)
            _write(payload_path, payload)

            hide(cover_path, payload_path, stego_path)
            n = extract(stego_path, out_path)

            self.assertEqual(n, len(payload))
            with open(out_path, "rb") as f:
                self.assertEqual(f.read(), payload)

    def test_round_trip_rgb(self):
        self._round_trip("RGB", (32, 32), b"the quick brown fox")

    def test_round_trip_rgba_ignores_alpha(self):
        self._round_trip("RGBA", (32, 32), b"payload under RGBA")

    def test_round_trip_grayscale(self):
        self._round_trip("L", (64, 64), b"grayscale payload")

    def test_round_trip_empty_payload(self):
        self._round_trip("RGB", (16, 16), b"")

    def test_header_encodes_magic_version_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            payload_path = os.path.join(tmp, "payload.bin")

            Image.new("RGB", (16, 16), (10, 20, 30)).save(cover_path)
            payload = b"hello world"
            _write(payload_path, payload)
            hide(cover_path, payload_path, stego_path)

            # White-box: read the header LSBs straight back out.
            with Image.open(stego_path) as img:
                arr, flat = m._load(img)
                idx = m._embeddable_indices(img, arr)
                header = np.packbits(flat[idx[: HEADER_LEN * 8]] & 1).tobytes()
            magic, version, length = m._HEADER.unpack(header)
            self.assertEqual(magic, MAGIC)
            self.assertEqual(version, FORMAT_VERSION)
            self.assertEqual(length, len(payload))

    def test_plain_image_raises_invalid_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = os.path.join(tmp, "plain.png")
            out = os.path.join(tmp, "out.bin")
            Image.new("RGB", (16, 16), (1, 2, 3)).save(plain)
            with self.assertRaises(InvalidHeaderError):
                extract(plain, out)

    def test_image_too_small_raises_image_too_small(self):
        with tempfile.TemporaryDirectory() as tmp:
            tiny = os.path.join(tmp, "tiny.png")
            out = os.path.join(tmp, "out.bin")
            Image.new("RGB", (1, 1), (0, 0, 0)).save(tiny)
            with self.assertRaises(ImageTooSmallError):
                extract(tiny, out)

    def test_unsupported_version_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            payload_path = os.path.join(tmp, "payload.bin")
            out_path = os.path.join(tmp, "out.bin")

            Image.new("RGB", (16, 16), (5, 5, 5)).save(cover_path)
            _write(payload_path, b"from a newer version")

            original = m.FORMAT_VERSION
            try:
                m.FORMAT_VERSION = original + 1  # embed as a "future" version
                hide(cover_path, payload_path, stego_path)
            finally:
                m.FORMAT_VERSION = original  # extract as the supported version
            with self.assertRaises(UnsupportedVersionError):
                extract(stego_path, out_path)

    def test_truncated_stego_raises_truncated_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            cropped_path = os.path.join(tmp, "cropped.png")
            payload_path = os.path.join(tmp, "payload.bin")
            out_path = os.path.join(tmp, "out.bin")

            Image.new("RGB", (32, 32), (9, 9, 9)).save(cover_path)
            _write(payload_path, bytes(range(200)))
            hide(cover_path, payload_path, stego_path)

            # Crop keeping full width (preserves row-major order, so the header
            # stays byte-aligned) but far fewer rows, so the declared payload
            # length no longer fits. Exercises the length-exceeds-capacity branch.
            with Image.open(stego_path) as img:
                img.crop((0, 0, 32, 2)).save(cropped_path)
            with self.assertRaises(TruncatedPayloadError):
                extract(cropped_path, out_path)


if __name__ == "__main__":
    unittest.main()