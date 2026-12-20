"""Hsinchu forecast from the Central Weather Administration open data.

F-D0047-053: township forecast for 新竹市 (hourly temperature, 3-hourly weather/rain/wind).
F-D0047-055: one-week forecast for 新竹市 (12-hour day/night periods, UV index).
"""
import asyncio
import logging
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

import httpx

from ..frames import TZ

URL_3H = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-053"
URL_WEEK = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-055"
LOCATION = "東區"
log = logging.getLogger(__name__)


class MissingKey(Exception):
    pass


@dataclass
class Hour:
    time: datetime
    temp: float
    desc: str
    pop: int | None


@dataclass
class Day:
    date: date
    desc: str
    t_max: float
    t_min: float
    pop: int | None


@dataclass
class Weather:
    temp: float
    apparent: float | None
    humidity: int
    wind_dir: str
    beaufort: int
    comfort: str
    desc: str
    summary: str
    t_min: float
    t_max: float
    uv: int | None
    uv_level: str
    hours: list[Hour] = field(default_factory=list)
    days: list[Day] = field(default_factory=list)
    as_of: datetime | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["as_of"] = self.as_of.isoformat() if self.as_of else None
        d["hours"] = [{**asdict(h), "time": h.time.isoformat()} for h in self.hours]
        d["days"] = [{**asdict(x), "date": x.date.isoformat()} for x in self.days]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Weather":
        d = dict(d)
        d["hours"] = [Hour(**{**h, "time": datetime.fromisoformat(h["time"])}) for h in d["hours"]]
        d["days"] = [Day(**{**x, "date": date.fromisoformat(x["date"])}) for x in d["days"]]
        d["as_of"] = datetime.fromisoformat(d["as_of"]) if d.get("as_of") else None
        return cls(**d)


def _elements(data: dict) -> dict[str, list[dict]]:
    locs = data["records"]["Locations"][0]["Location"]
    loc = next((l for l in locs if l["LocationName"] == LOCATION), locs[0])
    return {e["ElementName"]: e["Time"] for e in loc["WeatherElement"]}


def _val(t: dict, key: str | None = None):
    v = t["ElementValue"][0]
    return v[key] if key else next(iter(v.values()))


def _points(times: list[dict]) -> list[tuple[datetime, dict]]:
    return [(datetime.fromisoformat(t["DataTime"]), t) for t in times]


def _periods(times: list[dict]) -> list[tuple[datetime, datetime, dict]]:
    return [(datetime.fromisoformat(t["StartTime"]), datetime.fromisoformat(t["EndTime"]), t) for t in times]


def _at(points: list[tuple[datetime, dict]], when: datetime) -> dict:
    """Latest point at or before `when` (or the first one)."""
    past = [t for at, t in points if at <= when]
    return past[-1] if past else points[0][1]


def _during(periods: list[tuple[datetime, datetime, dict]], when: datetime) -> dict | None:
    return next((t for s, e, t in periods if s <= when < e), None)


async def _get(client: httpx.AsyncClient, url: str, api_key: str) -> dict:
    r = await client.get(url, params={"Authorization": api_key, "LocationName": LOCATION, "format": "JSON"},
                         timeout=15)
    r.raise_for_status()
    return r.json()


def _week(data: dict, now: datetime) -> tuple[list[Day], int | None, str]:
    el = _elements(data)
    by_day: dict[date, dict] = {}
    for s, _e, t in _periods(el["天氣現象"]):
        d = by_day.setdefault(s.date(), {"desc": None, "max": [], "min": [], "pop": []})
        if d["desc"] is None or 6 <= s.hour < 18:  # prefer the daytime description
            d["desc"] = _val(t, "Weather")
    for name, key, col in (("最高溫度", "MaxTemperature", "max"), ("最低溫度", "MinTemperature", "min"),
                           ("12小時降雨機率", "ProbabilityOfPrecipitation", "pop")):
        for s, _e, t in _periods(el.get(name, [])):
            v = _val(t, key)
            if s.date() in by_day and v not in ("-", "", None):
                by_day[s.date()][col].append(float(v))
    days = [Day(k, v["desc"], max(v["max"]), min(v["min"]), int(max(v["pop"])) if v["pop"] else None)
            for k, v in sorted(by_day.items()) if v["max"] and v["min"] and k >= now.date()]
    uv_t = next((t for s, e, t in _periods(el.get("紫外線指數", [])) if s.date() == now.date()), None)
    uv = int(_val(uv_t, "UVIndex")) if uv_t else None
    return days[:7], uv, (_val(uv_t, "UVExposureLevel") if uv_t else "")


async def fetch_hsinchu(client: httpx.AsyncClient, api_key: str, now: datetime | None = None) -> Weather:
    if not api_key:
        raise MissingKey("CWA_API_KEY not set")
    now = now or datetime.now(TZ)
    three, week = await asyncio.gather(_get(client, URL_3H, api_key), _get(client, URL_WEEK, api_key),
                                       return_exceptions=True)
    if isinstance(three, BaseException):
        raise three
    el = _elements(three)

    temps = _points(el["溫度"])
    cur = lambda name: _at(_points(el[name]), now) if name in el else None
    temp = float(_val(_at(temps, now)))
    apparent_t, humid_t, comfort_t = cur("體感溫度"), cur("相對濕度"), cur("舒適度指數")
    window = [float(_val(t)) for at, t in temps if now - timedelta(hours=3) <= at <= now + timedelta(hours=24)]

    wx, pop, summ = (_periods(el[n]) for n in ("天氣現象", "3小時降雨機率", "天氣預報綜合描述"))
    wx_now = _during(wx, now) or wx[0][2]
    sm_now = _during(summ, now) or summ[0][2]
    ws_now, wd_now = cur("風速"), cur("風向")

    # Next 12 hours, hourly. Temperature is hourly in the dataset; weather and rain chance are
    # 3-hourly, so each hour takes the values of the 3-hour period it falls in.
    start = now.replace(minute=0, second=0, microsecond=0)
    temp_at = dict((at, t) for at, t in temps)
    hours = []
    for i in range(12):
        at = start + timedelta(hours=i)
        if at not in temp_at:
            break
        w = _during(wx, at)
        p = _during(pop, at)
        hours.append(Hour(at, float(_val(temp_at[at])), _val(w, "Weather") if w else "",
                          int(_val(p)) if p else None))

    days, uv, uv_level = ([], None, "")
    if isinstance(week, BaseException):
        log.warning("week forecast failed: %r", week)
    else:
        try:
            days, uv, uv_level = _week(week, now)
        except (KeyError, IndexError, ValueError) as e:
            log.warning("week forecast unreadable: %r", e)

    return Weather(
        temp=temp,
        apparent=float(_val(apparent_t)) if apparent_t else None,
        humidity=int(_val(humid_t)) if humid_t else 0,
        wind_dir=_val(wd_now, "WindDirection"),
        beaufort=int(_val(ws_now, "BeaufortScale")),
        comfort=_val(comfort_t, "ComfortIndexDescription") if comfort_t else "",
        desc=_val(wx_now, "Weather"),
        summary=_val(sm_now),
        t_min=min(window or [temp]), t_max=max(window or [temp]),
        uv=uv, uv_level=uv_level, hours=hours, days=days, as_of=now,
    )
