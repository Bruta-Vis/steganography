import os
import tempfile
import unittest

from PIL import Image

from stego.image_lsb import (
    HEADER_LEN,
    InsufficientCapacityError,
    capacity_bytes,
    check_capacity,
    extract,
    hide,
)

# Capacity figures below assume HEADER_LEN (currently 9). If the header layout
# changes, these literals change with it.


class CapacityTests(unittest.TestCase):
    def test_round_trip_exact_capacity_and_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            payload_path = os.path.join(tmp, "payload.bin")
            out_path = os.path.join(tmp, "out.bin")

            cover = Image.new("RGB", (8, 8), color=(120, 45, 200))
            cover.save(cover_path)

            cap = capacity_bytes(cover)  # 8*8*3//8 - 9 = 15
            payload = bytes(range(cap))
            with open(payload_path, "wb") as f:
                f.write(payload)

            hide(cover_path, payload_path, stego_path)
            extract(stego_path, out_path)
            with open(out_path, "rb") as f:
                self.assertEqual(payload, f.read())

            overflow_path = os.path.join(tmp, "overflow.bin")
            with open(overflow_path, "wb") as f:
                f.write(bytes(range(cap + 1)))
            with self.assertRaises(InsufficientCapacityError):
                hide(cover_path, overflow_path, stego_path)

    def test_capacity_differs_by_mode_with_alpha_excluded(self):
        size = (16, 16)  # depends on HEADER_LEN
        self.assertEqual(capacity_bytes(Image.new("RGB", size)), 87)
        self.assertEqual(capacity_bytes(Image.new("RGBA", size)), 87)
        self.assertEqual(capacity_bytes(Image.new("L", size)), 23)

    def test_capacity_bytes_never_negative(self):
        # 1x1 RGB holds 3 bits = 0 bytes, which is below the header size.
        self.assertEqual(capacity_bytes(Image.new("RGB", (1, 1))), 0)

    def test_error_message_has_required_and_available(self):
        img = Image.new("RGB", (10, 10))  # 300 bits // 8 = 37; 37 - 9 = 28 available
        with self.assertRaises(InsufficientCapacityError) as err:
            check_capacity(img, payload_len=40, header_len=HEADER_LEN)
        message = str(err.exception)
        self.assertIn("40", message)
        self.assertIn("28", message)

    def test_tiny_image_rejects_cleanly(self):
        img = Image.new("RGB", (1, 1))
        with self.assertRaises(InsufficientCapacityError) as err:
            check_capacity(img, payload_len=1, header_len=HEADER_LEN)
        self.assertIn("header needs", str(err.exception))

    def test_capacity_minus_header_boundary(self):
        img = Image.new("RGB", (20, 20))
        boundary = capacity_bytes(img)
        check_capacity(img, payload_len=boundary, header_len=HEADER_LEN)
        with self.assertRaises(InsufficientCapacityError):
            check_capacity(img, payload_len=boundary + 1, header_len=HEADER_LEN)

    def test_palette_mode_rejected(self):
        with self.assertRaises(Exception):
            capacity_bytes(Image.new("P", (16, 16)))


if __name__ == "__main__":
    unittest.main()
