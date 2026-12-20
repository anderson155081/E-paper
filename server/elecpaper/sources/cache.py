"""Keep the last good value of a remote source, on disk, so a failure shows stale data instead of nothing."""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Generic, TypeVar

from ..frames import TZ

T = TypeVar("T")
log = logging.getLogger(__name__)


class Cached(Generic[T]):
    def __init__(self, name: str, data_dir: Path,
                 encode: Callable[[T], Any] = lambda v: v, decode: Callable[[Any], T] = lambda v: v):
        self.path = Path(data_dir) / "cache" / f"{name}.json"
        self.encode, self.decode = encode, decode

    def last(self) -> tuple[T | None, datetime | None]:
        if not self.path.exists():
            return None, None
        try:
            d = json.loads(self.path.read_text())
            return self.decode(d["value"]), datetime.fromisoformat(d["at"])
        except (ValueError, KeyError, TypeError) as e:  # cache from an older format: ignore it
            log.warning("cache %s unreadable: %r", self.path.stem, e)
            return None, None

    async def get(self, fetch: Callable[[], Awaitable[T]]) -> tuple[T | None, datetime | None, bool]:
        try:
            value = await fetch()
        except Exception as e:  # any network/parse failure falls back to the last good value
            log.warning("source %s failed: %r", self.path.stem, e)
            v, at = self.last()
            return v, at, True
        at = datetime.now(TZ)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"value": self.encode(value), "at": at.isoformat()}, ensure_ascii=False))
        return value, at, False
