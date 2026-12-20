import json
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest
import respx

from elecpaper.frames import TZ
from elecpaper.sources import weather

FX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 20, 13, 0, tzinfo=TZ)


def mock_cwa(week_status=200):
    respx.get(url__regex=r".*F-D0047-053.*").mock(
        return_value=httpx.Response(200, json=json.loads((FX / "cwa_hsinchu_real.json").read_text())))
    respx.get(url__regex=r".*F-D0047-055.*").mock(
        return_value=httpx.Response(week_status, json=json.loads((FX / "cwa_week_real.json").read_text())
                                    if week_status == 200 else {}))


@respx.mock
async def test_current_conditions():
    mock_cwa()
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert w.temp == 16 or w.temp == 15
    assert w.desc == "短暫雨"
    assert w.apparent is not None and 0 < w.humidity <= 100
    assert w.wind_dir == "東北風" and w.beaufort >= 1
    assert w.comfort == "寒冷"
    assert w.summary.startswith("短暫雨")
    assert w.t_min <= w.temp <= w.t_max


@respx.mock
async def test_hours_every_hour_for_twelve_hours():
    mock_cwa()
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert len(w.hours) == 12
    gaps = {(b.time - a.time).total_seconds() for a, b in zip(w.hours, w.hours[1:])}
    assert gaps == {3600}
    assert w.hours[0].time == NOW.replace(minute=0)
    # weather and rain chance come from the 3-hour period containing each hour
    assert w.hours[0].desc == "短暫雨" and w.hours[0].pop == 30      # 13:00 is in 12:00–15:00
    assert w.hours[1].pop == 30                                      # 14:00 still in 12:00–15:00
    assert w.hours[2].desc == "陰" and w.hours[2].pop == 20          # 15:00 starts the next period
    assert all(h.pop is None or 0 <= h.pop <= 100 for h in w.hours)


@respx.mock
async def test_week_days():
    mock_cwa()
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert [d.date for d in w.days][:2] == [date(2026, 12, 20), date(2026, 12, 21)]
    assert 6 <= len(w.days) <= 7
    assert all(d.t_min <= d.t_max for d in w.days)
    assert w.days[1].desc == "多雲時晴"          # daytime description wins
    assert w.uv == 2 and w.uv_level == "低量級"


@respx.mock
async def test_week_failure_still_returns_today():
    mock_cwa(week_status=500)
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert w.days == [] and w.uv is None and len(w.hours) == 12


async def test_weather_requires_key():
    async with httpx.AsyncClient() as c:
        with pytest.raises(weather.MissingKey):
            await weather.fetch_hsinchu(c, "", now=NOW)


@respx.mock
async def test_roundtrip_dict():
    mock_cwa()
    async with httpx.AsyncClient() as c:
        w = await weather.fetch_hsinchu(c, "KEY", now=NOW)
    assert weather.Weather.from_dict(json.loads(json.dumps(w.to_dict()))) == w
