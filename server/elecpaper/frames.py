import json
import threading
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

import numpy as np

from .epaper import frame_hash, pack, preview_png

TZ = ZoneInfo("Asia/Taipei")


class Frame(NamedTuple):
    data: bytes
    hash: str
    preview: bytes
    page: str
    created_at: datetime


class FrameStore:
    """Holds the frame the wall should show; persisted so a restart keeps it."""

    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._current: Frame | None = self._load()

    def _load(self) -> Frame | None:
        meta = self.dir / "current.json"
        if not meta.exists():
            return None
        m = json.loads(meta.read_text())
        return Frame((self.dir / "current.bin").read_bytes(), m["hash"],
                     (self.dir / "current.png").read_bytes(), m["page"],
                     datetime.fromisoformat(m["created_at"]))

    def set(self, indices: np.ndarray, page: str) -> Frame:
        data = pack(indices)
        f = Frame(data, frame_hash(data), preview_png(indices), page, datetime.now(TZ))
        with self._lock:
            (self.dir / "current.bin").write_bytes(f.data)
            (self.dir / "current.png").write_bytes(f.preview)
            (self.dir / "current.json").write_text(json.dumps(
                {"hash": f.hash, "page": f.page, "created_at": f.created_at.isoformat()}))
            self._current = f
        return f

    def current(self) -> Frame | None:
        return self._current
