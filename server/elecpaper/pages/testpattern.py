from PIL import Image, ImageDraw

from ..epaper import PURE_RGB, Color, to_native


def build(orientation: str) -> Image.Image:
    """Six colour bands, a border, and an arrow marking the top-left corner."""
    w, h = (1600, 1200) if orientation == "landscape" else (1200, 1600)
    img = Image.new("RGB", (w, h), PURE_RGB[Color.WHITE])
    d = ImageDraw.Draw(img)
    colors = [Color.BLACK, Color.WHITE, Color.YELLOW, Color.RED, Color.BLUE, Color.GREEN]
    band = h // 6
    for i, c in enumerate(colors):
        d.rectangle([0, i * band, w, (i + 1) * band], fill=PURE_RGB[c])
    d.rectangle([0, 0, w - 1, h - 1], outline=PURE_RGB[Color.RED], width=8)
    d.polygon([(20, 20), (220, 20), (20, 220)], fill=PURE_RGB[Color.WHITE])
    return to_native(img, orientation)
