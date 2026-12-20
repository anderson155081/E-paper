from datetime import datetime, timedelta

import numpy as np

from ..epaper import quantize_exact, to_native
from ..render import HtmlRenderer
from ..sources.aqi import Aqi
from ..sources.models import Quote
from ..sources.weather import Weather
from .stocks import build_context

WEEKDAYS = "一二三四五六日"


def aqi_color(v: int) -> str:
    return "green" if v <= 50 else "yellow" if v <= 100 else "red"


def icon_for(desc: str) -> str:
    if "雷" in desc:
        return "storm"
    if "雨" in desc:
        return "rain"
    if "晴" in desc and ("雲" in desc or "陰" in desc):
        return "partly"
    if "晴" in desc:
        return "sun"
    return "cloud"


def context(weather: Weather | None, aqi: Aqi | None, stocks_ctx: dict | None, now: datetime,
            orientation: str, updated: datetime | None = None, stale: bool = False) -> dict:
    return {
        "w": weather, "a": aqi, "s": stocks_ctx, "now": now,
        "date_big": f"{now.month}月{now.day}日", "weekday": f"星期{WEEKDAYS[now.weekday()]}",
        "icon": icon_for(weather.desc) if weather else None,
        "aqi_color": aqi_color(aqi.aqi) if aqi else None,
        "landscape": orientation == "landscape",
        "updated": updated, "stale": stale,
    }


async def build(renderer: HtmlRenderer, weather: Weather | None, aqi: Aqi | None, stocks_ctx: dict | None,
                now: datetime, orientation: str, updated: datetime | None = None, stale: bool = False) -> np.ndarray:
    size = (1600, 1200) if orientation == "landscape" else (1200, 1600)
    ctx = context(weather, aqi, stocks_ctx, now, orientation, updated, stale)
    img = await renderer.render("weather.html", ctx, size)
    return quantize_exact(to_native(img, orientation))


def sample(now: datetime) -> tuple[Weather, Aqi, dict]:
    """Realistic data for previews and tests."""
    w = Weather(16, 13, 21, "多雲時晴", [(now + timedelta(hours=3 * i), p) for i, p in enumerate([10, 20, 60, 30])], now)
    a = Aqi(62, "普通", 18, "新竹", now)
    q = [Quote("tw", "2330", "台積電", 2125, 35, 1.67, "TWD", now),
         Quote("tw", "0050", "元大台灣50", 90, -0.4, -0.44, "TWD", now),
         Quote("us", "AAPL", "AAPL", 337.76, 9.03, 2.75, "USD", now),
         Quote("crypto", "BTC", "比特幣", 46363, -754, -1.6, "USD", now)]
    return w, a, build_context(q, {}, 32.4, False, now)
