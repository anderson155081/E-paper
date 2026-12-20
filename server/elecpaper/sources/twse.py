from datetime import datetime

import httpx

from ..frames import TZ
from .models import Quote

URL = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"


def _num(s: str | None) -> float | None:
    try:
        v = float(s)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


async def fetch_quotes(client: httpx.AsyncClient, codes: list[str]) -> list[Quote]:
    if not codes:
        return []
    ex_ch = "|".join(f"tse_{c}.tw|otc_{c}.tw" for c in codes)  # unknown market: ask both, keep hits
    r = await client.get(URL, params={"ex_ch": ex_ch, "json": "1", "delay": "0"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    r.raise_for_status()
    out = []
    for m in r.json().get("msgArray", []):
        prev = _num(m.get("y"))
        price = _num(m.get("z")) or _num((m.get("b") or "").split("_")[0]) or prev
        if price is None or prev is None:
            continue
        ts = int(m.get("tlong", "0")) / 1000
        out.append(Quote("tw", m["c"], m.get("n", m["c"]), price, price - prev,
                         (price - prev) / prev * 100, "TWD",
                         datetime.fromtimestamp(ts, TZ) if ts else datetime.now(TZ)))
    if not out:
        raise ValueError("TWSE response contained no quotes")
    return out
