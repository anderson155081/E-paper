from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal


@dataclass
class Quote:
    market: str
    code: str
    name: str
    price: float
    change: float
    change_pct: float
    currency: Literal["TWD", "USD"]
    as_of: datetime

    def to_dict(self) -> dict:
        d = asdict(self)
        d["as_of"] = self.as_of.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Quote":
        return cls(**{**d, "as_of": datetime.fromisoformat(d["as_of"])})
