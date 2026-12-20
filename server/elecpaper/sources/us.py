"""US quotes from Yahoo Finance's public chart endpoint (unofficial; isolated here so it can be swapped)."""
import asyncio
from datetime import datetime

import httpx

from ..frames import TZ
from .models import Quote

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{code}"


async def _one(client: httpx.AsyncClient, code: str) -> Quote:
    r = await client.get(URL.format(code=code), params={"range": "1d", "interval": "1d"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    r.raise_for_status()
    m = r.json()["chart"]["result"][0]["meta"]
    price, prev = float(m["regularMarketPrice"]), float(m["chartPreviousClose"])
    return Quote("us", code, code, price, price - prev, (price - prev) / prev * 100, "USD",
                 datetime.fromtimestamp(m["regularMarketTime"], TZ))


async def fetch_quotes(client: httpx.AsyncClient, codes: list[str]) -> list[Quote]:
    return list(await asyncio.gather(*(_one(client, c) for c in codes)))
