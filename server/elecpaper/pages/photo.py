from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from ..epaper import PURE_RGB, Color, quantize_dither, quantize_exact, to_native

FONT = Path(__file__).parent.parent / "fonts" / "NotoSansTC-Bold.otf"
WEEKDAYS = "一二三四五六日"


def date_label(d: date) -> str:
    return f"{d.month}月{d.day}日 週{WEEKDAYS[d.weekday()]}"


def build(photo_path: Path, orientation: str, show_date: bool, today: date,
          focus: tuple[float, float] = (0.5, 0.5)) -> np.ndarray:
    """focus: which part of the photo to keep when cropping, 0–1 from left/top (like CSS object-position)."""
    size = (1600, 1200) if orientation == "landscape" else (1200, 1600)
    img = ImageOps.fit(Image.open(photo_path).convert("RGB"), size, Image.Resampling.LANCZOS, centering=focus)
    img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.2)).enhance(1.1)
    idx = quantize_dither(to_native(img, orientation))
    if not show_date:
        return idx
    # Draw the label in logical orientation, then snap it (no dithering) over the photo.
    label = Image.new("RGB", size, (1, 2, 3))  # sentinel = transparent
    d = ImageDraw.Draw(label)
    font = ImageFont.truetype(str(FONT), 44)
    text = date_label(today)
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    pad = 24
    x1, y1 = size[0] - 40, size[1] - 40
    x0, y0 = x1 - (r - l) - 2 * pad, y1 - (b - t) - 2 * pad
    d.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=PURE_RGB[Color.WHITE])
    d.text((x0 + pad - l, y0 + pad - t), text, font=font, fill=PURE_RGB[Color.BLACK])
    native = to_native(label, orientation)
    mask = np.any(np.asarray(native) != (1, 2, 3), axis=2)
    snapped = quantize_exact(native)
    idx[mask] = snapped[mask]
    return idx
