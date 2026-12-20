from datetime import datetime

import numpy as np

from ..epaper import quantize_exact, to_native
from ..render import HtmlRenderer
from ..sources.models import Quote

WEEKDAYS = "一二三四五六日"


def _color(change: float) -> str:
    return "red" if change > 0 else "green" if change < 0 else "black"


def build_context(quotes: list[Quote], holdings: dict[tuple[str, str], float], usd_twd: float | None,
                  stale: bool, updated: datetime) -> dict:
    rows, total_value, total_pl = [], 0.0, 0.0
    for q in quotes:
        qty = holdings.get((q.market, q.code), 0) or 0
        rate = 1.0 if q.currency == "TWD" else usd_twd
        value = pl = None
        if qty and rate is not None:
            value, pl = q.price * qty * rate, q.change * qty * rate
            total_value += value
            total_pl += pl
        rows.append({"name": q.name, "code": q.code, "market": q.market, "currency": q.currency,
                     "price": q.price, "change": q.change, "change_pct": q.change_pct,
                     "color": _color(q.change), "quantity": qty or None,
                     "value_twd": value, "today_pl_twd": pl,
                     "price_twd": q.price * usd_twd if q.currency == "USD" and usd_twd else None})
    fx_missing = usd_twd is None and any(q.currency == "USD" for q in quotes)
    return {"rows": rows, "total_value_twd": total_value, "total_today_pl_twd": total_pl,
            "total_color": _color(total_pl), "fx_missing": fx_missing, "usd_twd": usd_twd,
            "stale": stale, "updated": updated,
            "date_label": f"{updated.month}月{updated.day}日 星期{WEEKDAYS[updated.weekday()]}",
            "has_holdings": any(r["quantity"] for r in rows)}


async def build(renderer: HtmlRenderer, ctx: dict, orientation: str) -> np.ndarray:
    size = (1600, 1200) if orientation == "landscape" else (1200, 1600)
    img = await renderer.render("stocks.html", {**ctx, "landscape": orientation == "landscape"}, size)
    return quantize_exact(to_native(img, orientation))
