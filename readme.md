# stego

A small program for embedding a text (or any binary) file inside an image using
**least-significant-bit (LSB) steganography**. Each hidden payload is prefixed
with a versioned header, and embedding refuses up front if the payload will not
fit the cover image.

## How it works

The payload is stored in the least-significant bit of each colour channel. Every
embedded blob begins with a 9-byte header:

| Field   | Size | Notes                                   |
| ------- | ---- | --------------------------------------- |
| magic   | 4 B  | `STEG`, identifies our payloads         |
| version | 1 B  | on-image format version (currently `1`) |
| length  | 4 B  | payload length in bytes (big-endian)    |

Extraction reads the header first, verifies the magic marker and version, then
reads exactly `length` bytes — no guessing, and a clear error on a mismatch.

By default the alpha channel of RGBA images is left untouched.

## Requirements

- Python 3.12 (pinned via `.python-version`)
- [uv](https://docs.astral.sh/uv/) for dependency and environment management

Runtime dependencies (`pillow`, `numpy`) and the dev dependency (`pytest`) are
declared in `pyproject.toml`.

## Setup

```bash
uv sync
```

`uv sync` creates `.venv/`, installs the `stego` package in editable mode, and
writes `uv.lock`. Because the package is installed (rather than relying on the
current directory), imports resolve no matter where you run commands from.

Dependencies were added with:

```bash
uv add pillow numpy
uv add --dev pytest
```

## Usage

A `stego` command is installed by `uv sync`:

```bash
# Hide secret.txt inside cover.png, writing stego.png
uv run stego hide cover.png secret.txt stego.png

# Recover the payload from stego.png into recovered.txt
uv run stego extract stego.png recovered.txt
```

Equivalently, via the module:

```bash
uv run python -m stego.image_lsb hide cover.png secret.txt stego.png
uv run python -m stego.image_lsb extract stego.png recovered.txt
```

## Testing

```bash
uv run pytest
```

This is the single canonical test command; it auto-syncs the environment first,
so there is no "forgot to activate the venv" failure mode, and it runs the same
way from any directory.

## Notes and limitations

- **Use a lossless format such as PNG.** JPEG re-encoding destroys the hidden
  data.
- Capacity is `width × height × usable_channels ÷ 8` minus the 9-byte header;
  `hide` raises `InsufficientCapacityError` if the payload is too large.
- For a payload whose bit pattern should look random, **encrypt or compress it
  before embedding**.
- The output image should look identical to the cover to the naked eye.
