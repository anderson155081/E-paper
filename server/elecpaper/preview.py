"""Dev helper: render a page with sample data to a PNG.  uv run python -m elecpaper.preview stocks /tmp/x.png"""
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

from .epaper import MEASURED_RGB
from .frames import TZ
from .render import HtmlRenderer
from .sources.models import Quote


def _png(idx, out: Path) -> None:
    import numpy as np
    lut = np.zeros((16, 3), np.uint8)
    for c, rgb in MEASURED_RGB.items():
        lut[c.value] = rgb
    Image.fromarray(lut[idx]).save(out)


async def main(page: str, out: Path, orientation: str = "portrait") -> None:
    r = HtmlRenderer()
    await r.start()
    now = datetime.now(TZ)
    try:
        if page == "stocks":
            from .pages import stocks
            q = [Quote("tw", "2330", "台積電", 2125, 35, 1.67, "TWD", now),
                 Quote("tw", "0050", "元大台灣50", 90, 0.05, 0.06, "TWD", now),
                 Quote("us", "AAPL", "AAPL", 337.76, 9.03, 2.75, "USD", now),
                 Quote("us", "NVDA", "NVDA", 181.2, -3.1, -1.68, "USD", now),
                 Quote("crypto", "BTC", "比特幣", 46363, -754, -1.6, "USD", now)]
            h = {("tw", "2330"): 1000, ("tw", "0050"): 2000, ("us", "AAPL"): 10, ("crypto", "BTC"): 0.05}
            idx = await stocks.build(r, stocks.build_context(q, h, 32.4, False, now), orientation)
        elif page == "weather":
            from .pages import weather
            w, s = weather.sample(now)
            idx = await weather.build(r, w, s, now, orientation, now, False)
        else:
            raise SystemExit(f"unknown page {page}")
        _png(idx, out)
    finally:
        await r.stop()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], Path(sys.argv[2]), *(sys.argv[3:4])))
