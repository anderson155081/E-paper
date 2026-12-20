import numpy as np
import pytest
from PIL import Image

from elecpaper.epaper import (
    FRAME_BYTES, Color, frame_hash, pack, preview_png, quantize_dither,
    quantize_exact, to_native,
)


def test_pack_two_pixels_per_byte_high_nibble_left():
    idx = np.full((1600, 1200), Color.WHITE, np.uint8)
    idx[0, 0] = Color.RED
    idx[0, 1] = Color.BLUE
    data = pack(idx)
    assert len(data) == FRAME_BYTES
    assert data[0] == 0x35
    assert data[1] == 0x11


def test_pack_rejects_wrong_shape():
    with pytest.raises(ValueError):
        pack(np.zeros((1200, 1600), np.uint8))


def test_quantize_exact_maps_pure_colors_and_antialias_edges():
    img = Image.new("RGB", (1200, 1600), (255, 255, 255))
    img.putpixel((5, 5), (250, 10, 10))
    img.putpixel((6, 5), (128, 128, 128))
    idx = quantize_exact(img)
    assert idx.shape == (1600, 1200)
    assert idx[5, 5] == Color.RED
    assert idx[5, 6] in (Color.BLACK, Color.WHITE)
    assert set(np.unique(idx)) <= {c.value for c in Color}


def test_quantize_dither_only_uses_palette_and_mixes_for_gray():
    idx = quantize_dither(Image.new("RGB", (1200, 1600), (128, 128, 128)))
    vals = set(np.unique(idx).tolist())
    assert vals <= {c.value for c in Color}
    assert len(vals) >= 2


def test_to_native_landscape_rotates():
    assert to_native(Image.new("RGB", (1600, 1200)), "landscape").size == (1200, 1600)


def test_to_native_portrait_keeps_size():
    assert to_native(Image.new("RGB", (1200, 1600)), "portrait").size == (1200, 1600)


def test_frame_hash_stable():
    assert frame_hash(b"abc") == frame_hash(b"abc") != frame_hash(b"abd")
    assert len(frame_hash(b"abc")) == 16


def test_preview_png_is_png():
    png = preview_png(np.full((1600, 1200), Color.WHITE, np.uint8))
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
