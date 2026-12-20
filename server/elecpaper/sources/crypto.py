from datetime import datetime

import httpx

from ..frames import TZ
from .models import Quote

URL = "https://api.coingecko.com/api/v3/simple/price"


async def fetch_btc(client: httpx.AsyncClient) -> Quote:
    r = await client.get(URL, params={"ids": "bitcoin", "vs_currencies": "usd,twd",
                                      "include_24hr_change": "true"}, timeout=10)
    r.raise_for_status()
    b = r.json()["bitcoin"]
    price, pct = float(b["usd"]), float(b["usd_24h_change"])
    change = price - price / (1 + pct / 100)
    return Quote("crypto", "BTC", "比特幣", price, change, pct, "USD", datetime.now(TZ))
