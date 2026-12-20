"""Spectra 6 palette, colour reduction and packing into the panel's native frame format."""
from __future__ import annotations

import hashlib
import io
from enum import IntEnum
from typing import Literal

import numpy as np
from PIL import Image

WIDTH = 1200
HEIGHT = 1600
FRAME_BYTES = WIDTH * HEIGHT // 2  # 960_000


class Color(IntEnum):
    BLACK = 0x0
    WHITE = 0x1
    YELLOW = 0x2
    RED = 0x3
    BLUE = 0x5
    GREEN = 0x6


# Pure colours: what the HTML templates use, and what crisp text is snapped to.
PURE_RGB: dict[Color, tuple[int, int, int]] = {
    Color.BLACK: (0, 0, 0),
    Color.WHITE: (255, 255, 255),
    Color.YELLOW: (255, 255, 0),
    Color.RED: (255, 0, 0),
    Color.BLUE: (0, 0, 255),
    Color.GREEN: (0, 255, 0),
}

# Approximate colours the panel really shows; photos are dithered against these.
MEASURED_RGB: dict[Color, tuple[int, int, int]] = {
    Color.BLACK: (25, 30, 33),
    Color.WHITE: (232, 232, 224),
    Color.YELLOW: (239, 222, 68),
    Color.RED: (178, 19, 24),
    Color.BLUE: (33, 87, 186),
    Color.GREEN: (57, 123, 73),
}

_ORDER = list(Color)


def _palette_image(rgb: dict[Color, tuple[int, int, int]]) -> tuple[Image.Image, np.ndarray]:
    """A 'P' image whose 256-entry palette cycles the six colours, plus a LUT to panel indices."""
    flat: list[int] = []
    for i in range(256):
        flat.extend(rgb[_ORDER[i % len(_ORDER)]])
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat)
    lut = np.array([_ORDER[i % len(_ORDER)].value for i in range(256)], np.uint8)
    return pal, lut


_PURE_PAL, _PURE_LUT = _palette_image(PURE_RGB)
_MEAS_PAL, _MEAS_LUT = _palette_image(MEASURED_RGB)


def _check_size(img: Image.Image) -> Image.Image:
    if img.size != (WIDTH, HEIGHT):
        raise ValueError(f"expected {WIDTH}x{HEIGHT}, got {img.size}")
    return img.convert("RGB")


def quantize_exact(img: Image.Image) -> np.ndarray:
    """Nearest pure colour per pixel, no dithering (for text and graphics)."""
    q = _check_size(img).quantize(palette=_PURE_PAL, dither=Image.Dither.NONE)
    return _PURE_LUT[np.asarray(q, np.uint8)]


def quantize_dither(img: Image.Image) -> np.ndarray:
    """Floyd–Steinberg against the measured panel colours (for photos)."""
    q = _check_size(img).quantize(palette=_MEAS_PAL, dither=Image.Dither.FLOYDSTEINBERG)
    return _MEAS_LUT[np.asarray(q, np.uint8)]


def to_native(img: Image.Image, orientation: Literal["portrait", "landscape"]) -> Image.Image:
    """Return a 1200x1600 image in panel orientation."""
    if orientation == "landscape":
        img = img.resize((HEIGHT, WIDTH)) if img.size != (HEIGHT, WIDTH) else img
        return img.transpose(Image.Transpose.ROTATE_270)  # 90° clockwise
    return img.resize((WIDTH, HEIGHT)) if img.size != (WIDTH, HEIGHT) else img


def pack(indices: np.ndarray) -> bytes:
    """Two pixels per byte, left pixel in the high nibble, row-major."""
    if indices.shape != (HEIGHT, WIDTH):
        raise ValueError(f"expected shape {(HEIGHT, WIDTH)}, got {indices.shape}")
    a = indices.astype(np.uint8)
    return ((a[:, 0::2] << 4) | (a[:, 1::2] & 0x0F)).tobytes()


def frame_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def preview_png(indices: np.ndarray) -> bytes:
    lut = np.zeros((16, 3), np.uint8)
    for c, rgb in MEASURED_RGB.items():
        lut[c.value] = rgb
    buf = io.BytesIO()
    Image.fromarray(lut[indices]).save(buf, "PNG", optimize=False, compress_level=3)
    return buf.getvalue()
