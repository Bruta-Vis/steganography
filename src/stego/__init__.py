"""stego — LSB steganography for lossless images."""

from .image_lsb import (
    FORMAT_VERSION,
    HEADER_LEN,
    MAGIC,
    InsufficientCapacityError,
    InvalidStegoError,
    StegoError,
    UnsupportedVersionError,
    capacity_bytes,
    check_capacity,
    extract,
    hide,
)

__all__ = [
    "MAGIC",
    "FORMAT_VERSION",
    "HEADER_LEN",
    "StegoError",
    "InsufficientCapacityError",
    "InvalidStegoError",
    "UnsupportedVersionError",
    "capacity_bytes",
    "check_capacity",
    "hide",
    "extract",
]

__version__ = "0.1.0"
