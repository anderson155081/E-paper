from datetime import date, datetime, timedelta

import numpy as np

from ..epaper import quantize_exact, to_native
from ..render import HtmlRenderer
from ..sources.models import Quote
from ..sources.weather import Day, Hour, Weather
from .stocks import build_context

WEEKDAYS = "一二三四五六日"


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


def day_label(d: date, today: date) -> str:
    return "今天" if d == today else "明天" if d == today + timedelta(days=1) else f"週{WEEKDAYS[d.weekday()]}"


def context(weather: Weather | None, stocks_ctx: dict | None, now: datetime, orientation: str,
            updated: datetime | None = None, stale: bool = False) -> dict:
    return {
        "w": weather, "s": stocks_ctx, "now": now,
        "date_big": f"{now.month}月{now.day}日", "weekday": f"星期{WEEKDAYS[now.weekday()]}",
        "icon": icon_for(weather.desc) if weather else None,
        "icon_for": icon_for,
        "day_label": lambda d: day_label(d, now.date()),
        "landscape": orientation == "landscape",
        "updated": updated, "stale": stale,
    }


async def build(renderer: HtmlRenderer, weather: Weather | None, stocks_ctx: dict | None, now: datetime,
                orientation: str, updated: datetime | None = None, stale: bool = False) -> np.ndarray:
    size = (1600, 1200) if orientation == "landscape" else (1200, 1600)
    img = await renderer.render("weather.html", context(weather, stocks_ctx, now, orientation, updated, stale), size)
    return quantize_exact(to_native(img, orientation))


def sample(now: datetime) -> tuple[Weather, dict]:
    """Realistic data for previews and tests."""
    start = now.replace(minute=0, second=0, microsecond=0)
    descs = ["多雲"] * 3 + ["陰短暫雨"] * 3 + ["陰"] * 3 + ["多雲"] * 3
    pops = [10] * 3 + [60] * 3 + [30] * 3 + [10] * 3
    temps = [15, 16, 16, 17, 16, 16, 15, 15, 14, 14, 13, 13]
    hours = [Hour(start + timedelta(hours=i), temps[i], descs[i], pops[i]) for i in range(12)]
    days = [Day(now.date() + timedelta(days=i), d, hi, lo, p) for i, (d, hi, lo, p) in enumerate([
        ("陰短暫雨", 17, 13, 60), ("多雲時晴", 19, 13, 10), ("晴時多雲", 21, 14, 0), ("晴時多雲", 22, 15, 0),
        ("多雲時陰", 20, 15, 20), ("陰時多雲短暫雨", 18, 14, 40), ("晴時多雲", 19, 13, 10)])]
    w = Weather(temp=15, apparent=13, humidity=86, wind_dir="東北風", beaufort=3, comfort="寒冷",
                desc="多雲", summary="多雲。降雨機率10%。溫度攝氏15度。寒冷。東北風 平均風速2-3級(每秒5公尺)。相對濕度81至86%。",
                t_min=13, t_max=17, uv=2, uv_level="低量級", hours=hours, days=days, as_of=now)
    q = [Quote("tw", "2330", "台積電", 2125, 35, 1.67, "TWD", now),
         Quote("tw", "0050", "元大台灣50", 90, 0.05, 0.06, "TWD", now),
         Quote("us", "NVDA", "NVDA", 141.22, 3.45, 2.5, "USD", now),
         Quote("crypto", "BTC", "比特幣", 46363, -754, -1.6, "USD", now)]
    return w, build_context(q, {}, 32.4, False, now)
