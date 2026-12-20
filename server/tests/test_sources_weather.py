import json
from datetime import datetime
from pathlib import Path

import httpx
import respx

from elecpaper.frames import TZ
from elecpaper.sources import aqi, weather

FX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 21, 7, 0, tzinfo=TZ)


@respx.mock
async def test_weather_parses_fixture():
    route = respx.get(url__startswith="https://opendata.cwa.gov.tw/").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "cwa_hsinchu.json").read_text())))
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert route.calls[0].request.url.params["Authorization"] == "KEY"
    assert w.temp == 14 and w.t_min == 13 and w.t_max == 19
    assert w.desc == "多雲"
    assert [p for _, p in w.pop_12h] == [10, 20, 40, 60]
    assert len(w.pop_12h) >= 2


async def test_weather_requires_key():
    async with httpx.AsyncClient() as c:
        try:
            await weather.fetch_hsinchu(c, "", now=NOW)
        except weather.MissingKey:
            pass
        else:
            raise AssertionError("expected MissingKey")


@respx.mock
async def test_aqi_parses_fixture():
    respx.get(url__startswith="https://data.moenv.gov.tw/").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "moenv_aqi.json").read_text())))
    async with httpx.AsyncClient() as c:
        a = await aqi.fetch_hsinchu(c, "KEY")
    assert a.aqi == 45 and a.status == "良好" and a.pm25 == 12 and a.site == "新竹"


@respx.mock
async def test_aqi_accepts_bare_list():
    data = json.loads((FX / "moenv_aqi.json").read_text())["records"]
    respx.get(url__startswith="https://data.moenv.gov.tw/").mock(return_value=httpx.Response(200, json=data))
    async with httpx.AsyncClient() as c:
        assert (await aqi.fetch_hsinchu(c, "KEY")).aqi == 45


@respx.mock
async def test_weather_parses_real_cwa_response():
    respx.get(url__startswith="https://opendata.cwa.gov.tw/").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "cwa_hsinchu_real.json").read_text())))
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=datetime(2026, 12, 20, 13, 0, tzinfo=TZ))
    assert w.temp == 15 and w.desc == "短暫雨"
    assert w.t_min <= w.temp <= w.t_max
    assert 1 <= len(w.pop_12h) <= 4 and w.pop_12h[0][1] == 30
