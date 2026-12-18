"""Tests for the typed error taxonomy."""

import os
import tempfile
import unittest

from PIL import Image

import stego.image_lsb as m
from stego.image_lsb import (
    ImageTooSmallError,
    InsufficientCapacityError,
    IntegrityError,
    InvalidHeaderError,
    InvalidStegoError,
    PayloadTooLargeError,
    StegoError,
    TruncatedPayloadError,
    UnsupportedVersionError,
    extract,
    hide,
)


class ErrorHierarchyTests(unittest.TestCase):
    def test_extraction_errors_are_invalid_stego(self):
        # Catching the umbrella must catch every extraction failure mode.
        for cls in (
                ImageTooSmallError,
                InvalidHeaderError,
                TruncatedPayloadError,
                IntegrityError,
        ):
            self.assertTrue(issubclass(cls, InvalidStegoError))

    def test_everything_is_a_stego_error(self):
        for cls in (
                InsufficientCapacityError,
                PayloadTooLargeError,
                UnsupportedVersionError,
                InvalidStegoError,
        ):
            self.assertTrue(issubclass(cls, StegoError))

    def test_unsupported_version_is_not_invalid_stego(self):
        # A well-formed but newer image is intentionally outside the umbrella.
        self.assertFalse(issubclass(UnsupportedVersionError, InvalidStegoError))

    def test_umbrella_catches_specific_subclass(self):
        # A caller that only knows about InvalidStegoError still handles a
        # specific failure.
        with tempfile.TemporaryDirectory() as tmp:
            plain = os.path.join(tmp, "plain.png")
            out = os.path.join(tmp, "out.bin")
            Image.new("RGB", (16, 16), (1, 2, 3)).save(plain)
            with self.assertRaises(InvalidStegoError):
                extract(plain, out)


class PayloadTooLargeTests(unittest.TestCase):
    def test_payload_over_limit_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cover_path = os.path.join(tmp, "cover.png")
            stego_path = os.path.join(tmp, "stego.png")
            payload_path = os.path.join(tmp, "payload.bin")

            Image.new("RGB", (16, 16), (7, 7, 7)).save(cover_path)
            with open(payload_path, "wb") as f:
                f.write(b"more than four bytes")

            original = m.MAX_PAYLOAD
            try:
                m.MAX_PAYLOAD = 4  # shrink the ceiling so a small payload trips it
                with self.assertRaises(PayloadTooLargeError):
                    hide(cover_path, payload_path, stego_path)
            finally:
                m.MAX_PAYLOAD = original

    def test_payload_too_large_is_not_capacity_error(self):
        # PayloadTooLargeError is a distinct format-limit failure, not a
        # per-image capacity failure.
        self.assertFalse(issubclass(PayloadTooLargeError, InsufficientCapacityError))


if __name__ == "__main__":
    unittest.main()