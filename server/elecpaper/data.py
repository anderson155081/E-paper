"""Gather everything a page needs, through last-good caches."""
import sqlite3
from datetime import datetime
from pathlib import Path

import httpx

from .config import Settings
from .pages.stocks import build_context
from .sources import aqi, crypto, fx, twse, us, weather
from .sources.cache import Cached
from .sources.models import Quote

DEFAULT_SYMBOLS = [("tw", "2330", "台積電"), ("tw", "0050", "元大台灣50"), ("crypto", "BTC", "比特幣")]


def symbols(conn: sqlite3.Connection) -> list[dict]:
    rows = [dict(r) for r in conn.execute("select market, code, name, quantity from symbols order by sort, id")]
    if not rows and conn.execute("select count(*) from settings where key='symbols_seeded'").fetchone()[0] == 0:
        for i, (m, c, n) in enumerate(DEFAULT_SYMBOLS):
            conn.execute("insert into symbols(market, code, name, quantity, sort) values(?,?,?,0,?)", (m, c, n, i))
        conn.execute("insert into settings(key, value) values('symbols_seeded', 'true')")
        return symbols(conn)
    return rows


def _quotes_cache(name: str, data_dir: Path) -> Cached:
    return Cached(name, data_dir, encode=lambda qs: [q.to_dict() for q in qs],
                  decode=lambda xs: [Quote.from_dict(x) for x in xs])


async def stocks_context(conn: sqlite3.Connection, settings: Settings, client: httpx.AsyncClient | None,
                         now: datetime) -> dict:
    syms = symbols(conn)
    by_market = {m: [s["code"] for s in syms if s["market"] == m] for m in ("tw", "us", "crypto")}
    stale = False
    times: list[datetime] = []

    async def get(name, fn):
        nonlocal stale
        cache = _quotes_cache(name, settings.data_dir)
        if client is None:
            v, at = cache.last()
            st = True
        else:
            v, at, st = await cache.get(fn)
        stale |= st
        if at:
            times.append(at)
        return v or []

    tw = await get("q_tw", lambda: twse.fetch_quotes(client, by_market["tw"])) if by_market["tw"] else []
    usq = await get("q_us", lambda: us.fetch_quotes(client, by_market["us"])) if by_market["us"] else []
    btc = await get("q_btc", lambda: _one(crypto.fetch_btc(client))) if "BTC" in by_market["crypto"] else []
    rate_cache = Cached("fx_usd_twd", settings.data_dir)
    if client is None:
        rate = rate_cache.last()[0]
    else:
        rate, _, _ = await rate_cache.get(lambda: fx.fetch_usd_twd(client))

    found = {(q.market, q.code): q for q in [*tw, *usq, *btc]}
    names = {(s["market"], s["code"]): s["name"] for s in syms}
    ordered = []
    for s in syms:
        q = found.get((s["market"], s["code"]))
        if q:
            if names.get((q.market, q.code)) and q.market != "tw":
                q.name = names[(q.market, q.code)]
            ordered.append(q)
    holdings = {(s["market"], s["code"]): s["quantity"] for s in syms}
    # When any quote source failed, show the age of the oldest data actually on screen.
    updated = min(times) if stale and times else now
    return build_context(ordered, holdings, rate, stale, updated)


async def _one(coro) -> list[Quote]:
    return [await coro]


async def weather_and_aqi(settings: Settings, client: httpx.AsyncClient | None):
    """(weather, aqi, updated, stale): updated is the oldest fetch time shown; stale if any source failed."""
    wc = Cached("weather", settings.data_dir, encode=lambda w: w.to_dict(), decode=weather.Weather.from_dict)
    ac = Cached("aqi", settings.data_dir, encode=lambda a: a.to_dict(), decode=aqi.Aqi.from_dict)
    if client is None:
        (w, wat), (a, aat) = wc.last(), ac.last()
        ws = as_ = True
    else:
        w, wat, ws = await wc.get(lambda: weather.fetch_hsinchu(client, settings.cwa_api_key))
        a, aat, as_ = await ac.get(lambda: aqi.fetch_hsinchu(client, settings.moenv_api_key))
    times = [t for t in (wat, aat) if t]
    stale = (ws and w is not None) or (as_ and a is not None)
    return w, a, (min(times) if times else None), stale
