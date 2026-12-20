"""Regression tests for findings from the final whole-branch review."""
import json
from datetime import datetime, time
from pathlib import Path

import httpx
import pytest
import respx
from PIL import Image

from elecpaper import data, photos
from elecpaper.frames import TZ
from elecpaper.pages import stocks as stocks_page
from elecpaper.pages import weather as weather_page
from elecpaper.scheduler import Slot, load_slots, save_slots
from elecpaper.sources import twse, us
from elecpaper.sources.models import Quote

FX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 21, 14, 30, tzinfo=TZ)


# 1 — deleting every slot must not bring the defaults back
def test_empty_schedule_stays_empty(db_conn):
    assert len(load_slots(db_conn)) == 3          # first run seeds defaults
    save_slots(db_conn, [])
    assert load_slots(db_conn) == []


# 2 — stocks page shows when the data was last fetched, not render time, when stale
@respx.mock
async def test_stocks_context_uses_cache_time_when_stale(db_conn, settings):
    tw = respx.get(url__startswith="https://mis.twse.com.tw/")
    tw.mock(return_value=httpx.Response(200, json=json.loads((FX / "twse.json").read_text())))
    respx.get(url__startswith="https://api.coingecko.com/").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "coingecko.json").read_text())))
    respx.get(url__startswith="https://open.er-api.com/").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "fx.json").read_text())))
    async with httpx.AsyncClient() as c:
        first = await data.stocks_context(db_conn, settings, c, NOW)
        tw.mock(side_effect=httpx.ConnectError("down"))
        later = await data.stocks_context(db_conn, settings, c, NOW.replace(hour=16))
    assert later["stale"] is True
    assert later["updated"] < NOW.replace(hour=16)
    assert {r["code"] for r in later["rows"]} >= {"2330", "0050"}
    assert first["stale"] is False


# 3 — weather page carries an "updated at" line, marked when stale
def test_weather_template_shows_updated_time(renderer):
    w, a, s = weather_page.sample(NOW)
    html = renderer.env.get_template("weather.html").render(
        **weather_page.context(w, a, s, NOW, "portrait", updated=NOW.replace(hour=7, minute=5), stale=True),
        colors={}, fonts_url="", width=1200, height=1600)
    assert "更新於 07:05" in html and "資料延遲" in html


# 4 — TWSE response without quotes is a failure, so the cache keeps the last good value
@respx.mock
async def test_twse_empty_response_raises():
    respx.get(url__startswith="https://mis.twse.com.tw/").mock(return_value=httpx.Response(200, json={}))
    async with httpx.AsyncClient() as c:
        with pytest.raises(ValueError):
            await twse.fetch_quotes(c, ["2330"])


# 5 — one bad US ticker must not hide the others
@respx.mock
async def test_us_bad_ticker_keeps_good_ones():
    good = json.loads((FX / "yahoo_aapl.json").read_text())
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/AAPL").mock(return_value=httpx.Response(200, json=good))
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/APPL").mock(return_value=httpx.Response(404))
    async with httpx.AsyncClient() as c:
        qs = await us.fetch_quotes(c, ["AAPL", "APPL"])
    assert [q.code for q in qs] == ["AAPL"]


@respx.mock
async def test_us_all_bad_raises():
    respx.get(url__startswith="https://query1.finance.yahoo.com/").mock(return_value=httpx.Response(404))
    async with httpx.AsyncClient() as c:
        with pytest.raises(Exception):
            await us.fetch_quotes(c, ["APPL"])


# 6 — decompression bombs are rejected as unsupported files, not a 500
def test_decompression_bomb_rejected(db_conn, tmp_path, monkeypatch):
    import io
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    buf = io.BytesIO(); Image.new("RGB", (100, 100)).save(buf, "PNG")
    with pytest.raises(ValueError):
        photos.add(db_conn, tmp_path, buf.getvalue(), "bomb.png")


# 7 — the renderer recovers if Chromium dies
async def test_renderer_recovers_after_browser_crash():
    from elecpaper.render import HtmlRenderer
    r = HtmlRenderer()
    await r.start()
    try:
        await r._browser.close()
        img = await r.render("base.html", {"title": "x"}, (1200, 1600))
        assert img.size == (1200, 1600)
    finally:
        await r.stop()


# 12 — BTC also shows its TWD price
def test_crypto_row_has_twd_price():
    q = [Quote("crypto", "BTC", "比特幣", 46000, 100, 0.2, "USD", NOW)]
    row = stocks_page.build_context(q, {}, 32.0, False, NOW)["rows"][0]
    assert row["price_twd"] == pytest.approx(46000 * 32)
