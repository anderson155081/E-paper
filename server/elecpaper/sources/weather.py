"""Hsinchu forecast from the Central Weather Administration open data (F-D0047-053, township 3-hourly)."""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

import httpx

from ..frames import TZ

URL = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-053"
LOCATION = "東區"


class MissingKey(Exception):
    pass


@dataclass
class Weather:
    temp: float
    t_min: float
    t_max: float
    desc: str
    pop_12h: list[tuple[datetime, int]]
    as_of: datetime

    def to_dict(self) -> dict:
        d = asdict(self)
        d["as_of"] = self.as_of.isoformat()
        d["pop_12h"] = [(t.isoformat(), p) for t, p in self.pop_12h]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Weather":
        return cls(d["temp"], d["t_min"], d["t_max"], d["desc"],
                   [(datetime.fromisoformat(t), p) for t, p in d["pop_12h"]], datetime.fromisoformat(d["as_of"]))


def _elements(data: dict) -> dict[str, list[dict]]:
    loc = data["records"]["Locations"][0]["Location"]
    loc = next((l for l in loc if l["LocationName"] == LOCATION), loc[0])
    return {e["ElementName"]: e["Time"] for e in loc["WeatherElement"]}


def _first_value(t: dict) -> str:
    return next(iter(t["ElementValue"][0].values()))


async def fetch_hsinchu(client: httpx.AsyncClient, api_key: str, now: datetime | None = None) -> Weather:
    if not api_key:
        raise MissingKey("CWA_API_KEY not set")
    now = now or datetime.now(TZ)
    r = await client.get(URL, params={"Authorization": api_key, "LocationName": LOCATION, "format": "JSON"},
                         timeout=15)
    r.raise_for_status()
    el = _elements(r.json())

    temps = [(datetime.fromisoformat(t["DataTime"]), float(_first_value(t))) for t in el["溫度"]]
    past = [v for t, v in temps if t <= now]
    temp = past[-1] if past else temps[0][1]
    window = [v for t, v in temps if now - timedelta(hours=3) <= t <= now + timedelta(hours=24)] or [temp]

    periods = lambda name: [(datetime.fromisoformat(t["StartTime"]), datetime.fromisoformat(t["EndTime"]), t)
                            for t in el[name]]
    wx = periods("天氣現象")
    desc = next((t["ElementValue"][0]["Weather"] for s, e, t in wx if s <= now < e), wx[0][2]["ElementValue"][0]["Weather"])

    pops = [(s, int(_first_value(t))) for s, e, t in periods("3小時降雨機率")
            if e > now and s < now + timedelta(hours=12)][:4]
    return Weather(temp, min(window), max(window), desc, pops, now)
