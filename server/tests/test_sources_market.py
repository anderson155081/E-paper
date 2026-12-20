import json
from datetime import datetime
from pathlib import Path

import httpx
import pytest
import respx

from elecpaper.sources import crypto, fx, twse, us
from elecpaper.sources.cache import Cached

FX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FX / name).read_text())


@respx.mock
async def test_twse_parses_fixture():
    respx.get(url__startswith="https://mis.twse.com.tw/").mock(return_value=httpx.Response(200, json=load("twse.json")))
    async with httpx.AsyncClient() as c:
        q = {x.code: x for x in await twse.fetch_quotes(c, ["2330", "0050"])}
    assert q["2330"].name == "台積電" and q["2330"].price == 2125.0
    assert q["2330"].change == pytest.approx(35.0)
    assert q["2330"].change_pct == pytest.approx(35 / 2090 * 100)
    assert q["0050"].currency == "TWD" and q["0050"].market == "tw"


@respx.mock
async def test_twse_uses_bid_when_no_trade():
    respx.get(url__startswith="https://mis.twse.com.tw/").mock(return_value=httpx.Response(200, json=load("twse_notrade.json")))
    async with httpx.AsyncClient() as c:
        q = {x.code: x for x in await twse.fetch_quotes(c, ["2330", "0050"])}
    assert q["2330"].price == 2125.0


@respx.mock
async def test_us_parses_fixture():
    respx.get(url__startswith="https://query1.finance.yahoo.com/").mock(return_value=httpx.Response(200, json=load("yahoo_aapl.json")))
    async with httpx.AsyncClient() as c:
        (q,) = await us.fetch_quotes(c, ["AAPL"])
    assert q.price == 337.76 and q.change == pytest.approx(337.76 - 328.73) and q.currency == "USD"


@respx.mock
async def test_btc_parses_fixture():
    respx.get(url__startswith="https://api.coingecko.com/").mock(return_value=httpx.Response(200, json=load("coingecko.json")))
    async with httpx.AsyncClient() as c:
        q = await crypto.fetch_btc(c)
    assert q.code == "BTC" and q.price == 46363 and q.change_pct == pytest.approx(-1.5997, abs=1e-3)


@respx.mock
async def test_fx_parses_fixture():
    respx.get(url__startswith="https://open.er-api.com/").mock(return_value=httpx.Response(200, json=load("fx.json")))
    async with httpx.AsyncClient() as c:
        assert 25 < await fx.fetch_usd_twd(c) < 40


async def test_cached_returns_last_good_on_failure(tmp_path):
    c = Cached("x", tmp_path)
    async def ok(): return {"v": 1}
    async def bad(): raise httpx.ConnectError("down")
    v, when, stale = await c.get(ok)
    assert v == {"v": 1} and not stale and isinstance(when, datetime)
    v2, when2, stale2 = await Cached("x", tmp_path).get(bad)   # survives restart too
    assert v2 == {"v": 1} and stale2 and when2 == when


async def test_cached_never_succeeded(tmp_path):
    async def bad(): raise ValueError("bad json")
    assert await Cached("y", tmp_path).get(bad) == (None, None, True)
