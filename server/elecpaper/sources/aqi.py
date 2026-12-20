"""Hsinchu air quality from the Ministry of Environment open data (aqx_p_432)."""
from dataclasses import asdict, dataclass
from datetime import datetime

import httpx

from ..frames import TZ
from .weather import MissingKey

URL = "https://data.moenv.gov.tw/api/v2/aqx_p_432"
SITE = "新竹"


@dataclass
class Aqi:
    aqi: int
    status: str
    pm25: float
    site: str
    as_of: datetime

    def to_dict(self) -> dict:
        return {**asdict(self), "as_of": self.as_of.isoformat()}

    @classmethod
    def from_dict(cls, d: dict) -> "Aqi":
        return cls(**{**d, "as_of": datetime.fromisoformat(d["as_of"])})


async def fetch_hsinchu(client: httpx.AsyncClient, api_key: str) -> Aqi:
    if not api_key:
        raise MissingKey("MOENV_API_KEY not set")
    r = await client.get(URL, params={"api_key": api_key, "format": "JSON", "filters": f"sitename,EQ,{SITE}",
                                      "limit": "5"}, timeout=15)
    r.raise_for_status()
    data = r.json()
    records = data["records"] if isinstance(data, dict) else data
    rec = next(x for x in records if x["sitename"] == SITE)
    try:
        at = datetime.strptime(rec["publishtime"], "%Y/%m/%d %H:%M:%S").replace(tzinfo=TZ)
    except (KeyError, ValueError):
        at = datetime.now(TZ)
    return Aqi(int(rec["aqi"]), rec.get("status", ""), float(rec.get("pm2.5") or 0), SITE, at)
