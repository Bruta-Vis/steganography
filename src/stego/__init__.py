"""stego — LSB steganography for lossless images."""

from .image_lsb import (
    FORMAT_VERSION,
    HEADER_LEN,
    MAGIC,
    MAX_PAYLOAD,
    ImageTooSmallError,
    InsufficientCapacityError,
    IntegrityError,
    InvalidHeaderError,
    InvalidStegoError,
    PayloadTooLargeError,
    StegoError,
    TruncatedPayloadError,
    UnsupportedVersionError,
    capacity_bytes,
    check_capacity,
    extract,
    hide,
)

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
]

__version__ = "0.1.0"