"""What should the wall show now, and when to redraw it."""
import asyncio
import json
import logging
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Literal

import httpx
import numpy as np

from . import db, photos
from .config import Settings
from .data import stocks_context, weather_data
from .epaper import quantize_exact, to_native
from .frames import TZ, FrameStore
from .pages import photo as photo_page
from .pages import stocks as stocks_page
from .pages import testpattern
from .pages import weather as weather_page
from .render import HtmlRenderer

log = logging.getLogger(__name__)
Page = Literal["photo", "weather", "stocks", "quiet"]
ALL_DAYS = {0, 1, 2, 3, 4, 5, 6}


@dataclass
class Slot:
    start: time
    end: time
    weekdays: set[int]
    page: Page


DEFAULT_SLOTS = [
    Slot(time(7, 0), time(9, 0), set(ALL_DAYS), "weather"),
    Slot(time(13, 30), time(15, 0), {0, 1, 2, 3, 4}, "stocks"),
    Slot(time(23, 0), time(7, 0), set(ALL_DAYS), "quiet"),
]


@dataclass
class State:
    last_auto_refresh: datetime | None = None
    last_slot_key: str | None = None
    manual_page: str | None = None
    manual_until_slot_key: str | None = None
    manual_at: datetime | None = None
    last_photo_change: datetime | None = None
    current_photo: int | None = None


@dataclass
class Decision:
    page: str | None
    reason: Literal["slot_change", "interval", "photo_rotate", "manual_refresh", "none", "quiet"]


def _instances(slot: Slot, d: date) -> tuple[datetime, datetime] | None:
    """Start/end datetimes of the slot instance that starts on day d (None if not on that weekday)."""
    if d.weekday() not in slot.weekdays:
        return None
    start = datetime.combine(d, slot.start, TZ)
    end_day = d + timedelta(days=1) if slot.end <= slot.start else d
    return start, datetime.combine(end_day, slot.end, TZ)


def active_slot(now: datetime, slots: list[Slot]) -> tuple[str, str]:
    """(page, key). key changes whenever a new slot instance (or a gap between slots) begins."""
    now = now.astimezone(TZ)
    last_end = None
    for back in range(0, 8):
        d = now.date() - timedelta(days=back)
        for s in slots:
            inst = _instances(s, d)
            if not inst:
                continue
            start, end = inst
            if start <= now < end:
                return s.page, f"{s.page}@{start.isoformat()}"
            if end <= now and (last_end is None or end > last_end):
                last_end = end
    if last_end is None or last_end.date() < now.date():
        # No slot ended today (e.g. no slots at all): treat midnight as a boundary so a
        # "hold until the next slot" push can't last forever.
        return "photo", f"photo@{now.date().isoformat()}"
    return "photo", f"photo@{last_end.isoformat()}"


def decide(now: datetime, slots: list[Slot], state: State,
           photo_interval: timedelta = timedelta(hours=2),
           min_gap: timedelta = timedelta(minutes=60),
           manual_hold: timedelta | None = timedelta(hours=1)) -> Decision:
    """manual_hold: how long a manual push stays before the schedule resumes (None = until the next slot)."""
    page, key = active_slot(now, slots)
    if state.manual_page and state.manual_until_slot_key == key:
        # A hold saved by an older version has no timestamp: treat it as expired.
        if manual_hold is None or (state.manual_at and now - state.manual_at < manual_hold):
            # A pushed weather/stocks page keeps its numbers fresh; a pushed photo stays put.
            since = max(t for t in (state.manual_at, state.last_auto_refresh) if t)
            if state.manual_page in ("weather", "stocks") and now - since >= min_gap:
                return Decision(state.manual_page, "manual_refresh")
            return Decision(None, "none")
    if key != state.last_slot_key:
        return Decision(None, "quiet") if page == "quiet" else Decision(page, "slot_change")
    if page == "quiet":
        return Decision(None, "quiet")
    gap_ok = state.last_auto_refresh is None or now - state.last_auto_refresh >= min_gap
    if page == "photo":
        due = state.last_photo_change is None or now - state.last_photo_change >= photo_interval
        return Decision("photo", "photo_rotate") if due and gap_ok else Decision(None, "none")
    return Decision(page, "interval") if gap_ok else Decision(None, "none")


# ---------- persistence of slots / state ----------

def load_slots(conn: sqlite3.Connection) -> list[Slot]:
    rows = conn.execute("select start, end, weekdays, page from schedule order by id").fetchall()
    if not rows and not db.get_setting(conn, "schedule_seeded"):
        save_slots(conn, DEFAULT_SLOTS)
        return [Slot(s.start, s.end, set(s.weekdays), s.page) for s in DEFAULT_SLOTS]
    return [Slot(time.fromisoformat(r["start"]), time.fromisoformat(r["end"]),
                 set(json.loads(r["weekdays"])), r["page"]) for r in rows]


def save_slots(conn: sqlite3.Connection, slots: list[Slot]) -> None:
    with db.transaction(conn):
        conn.execute("delete from schedule")
        for s in slots:
            conn.execute("insert into schedule(start, end, weekdays, page) values(?,?,?,?)",
                         (s.start.strftime("%H:%M"), s.end.strftime("%H:%M"), json.dumps(sorted(s.weekdays)), s.page))
        db.set_setting(conn, "schedule_seeded", True)


def _load_state(conn) -> State:
    d = db.get_setting(conn, "runner_state") or {}
    for k in ("last_auto_refresh", "last_photo_change", "manual_at"):
        if d.get(k):
            d[k] = datetime.fromisoformat(d[k])
    return State(**d)


def _save_state(conn, s: State) -> None:
    d = asdict(s)
    for k in ("last_auto_refresh", "last_photo_change", "manual_at"):
        if d[k]:
            d[k] = d[k].isoformat()
    db.set_setting(conn, "runner_state", d)


DISPLAY_DEFAULTS = {"orientation": "portrait", "photo_interval_hours": 2, "show_date": False, "min_gap_minutes": 60,
                    "manual_hold_minutes": 60}  # 0 = keep a manual push until the next schedule slot


def display_settings(conn) -> dict:
    return {**DISPLAY_DEFAULTS, **(db.get_setting(conn, "display") or {})}


# ---------- runner ----------

NEXT = {"photo": "weather", "weather": "stocks", "stocks": "photo"}


class Runner:
    def __init__(self, conn: sqlite3.Connection, store: FrameStore, renderer: HtmlRenderer,
                 settings: Settings, fetch: bool = True):
        self.conn, self.store, self.renderer, self.settings = conn, store, renderer, settings
        self.fetch = fetch
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    async def _build(self, page: str, now: datetime, state: State, advance_photo: bool) -> np.ndarray:
        ds = display_settings(self.conn)
        orient = ds["orientation"]
        async with httpx.AsyncClient() if self.fetch else _NullCtx() as client:
            if page == "photo":
                pid = state.current_photo
                if advance_photo or pid is None or not photos.path(self.settings.data_dir, pid).exists():
                    pid = photos.next_id(self.conn, pid)
                if pid is None:
                    img = await self.renderer.render("empty.html", {"title": "還沒有照片",
                                                     "hint": "用手機 app 上傳照片後，這裡會開始輪播"},
                                                     (1600, 1200) if orient == "landscape" else (1200, 1600))
                    return quantize_exact(to_native(img, orient))
                state.current_photo = pid
                state.last_photo_change = now
                return await asyncio.to_thread(photo_page.build, photos.path(self.settings.data_dir, pid),
                                               orient, ds["show_date"], now.date(), photos.focus(self.conn, pid))
            if page == "weather":
                w, updated, stale = await weather_data(self.settings, client)
                s = await stocks_context(self.conn, self.settings, client, now)
                return await weather_page.build(self.renderer, w, s, now, orient, updated, stale)
            if page == "stocks":
                return await stocks_page.build(self.renderer, await stocks_context(self.conn, self.settings, client, now), orient)
            return quantize_exact(testpattern.build(orient))

    async def _show(self, page: str, now: datetime, state: State, advance_photo: bool) -> None:
        idx = await self._build(page, now, state, advance_photo)
        await asyncio.to_thread(self.store.set, idx, page)

    async def tick(self, now: datetime | None = None) -> Decision:
        now = now or datetime.now(TZ)
        async with self._lock:
            ds = display_settings(self.conn)
            slots = load_slots(self.conn)
            state = _load_state(self.conn)
            hold = timedelta(minutes=ds["manual_hold_minutes"]) if ds["manual_hold_minutes"] else None
            d = decide(now, slots, state, timedelta(hours=ds["photo_interval_hours"]),
                       timedelta(minutes=ds["min_gap_minutes"]), hold)
            key = active_slot(now, slots)[1]
            if state.manual_page and (key != state.manual_until_slot_key
                                      or (d.page and d.reason != "manual_refresh")):
                state.manual_page = state.manual_until_slot_key = state.manual_at = None
            if d.page:
                await self._show(d.page, now, state, advance_photo=d.reason == "photo_rotate"
                                 or (d.reason == "slot_change" and d.page == "photo"))
                state.last_auto_refresh = now
            state.last_slot_key = key
            _save_state(self.conn, state)
            return d

    async def push(self, page: str, now: datetime | None = None, photo_id: int | None = None) -> None:
        now = now or datetime.now(TZ)
        async with self._lock:
            state = _load_state(self.conn)
            if photo_id is not None:
                state.current_photo = photo_id
            await self._show(page, now, state, advance_photo=page == "photo" and photo_id is None
                             and self.current_page() == "photo")
            state.manual_page = page
            state.manual_until_slot_key = active_slot(now, load_slots(self.conn))[1]
            state.manual_at = now
            _save_state(self.conn, state)

    def current_page(self) -> str | None:
        f = self.store.current()
        return f.page if f else None

    async def on_button(self, name: str) -> None:
        cur = self.current_page() or "photo"
        if name == "next":
            await self.push(NEXT.get(cur, "photo"))
        else:
            state = _load_state(self.conn)
            await self.push(cur if cur in NEXT else "photo", photo_id=state.current_photo if cur == "photo" else None)

    def start(self) -> None:
        async def loop():
            while True:
                try:
                    await self.tick()
                except Exception:
                    log.exception("tick failed")
                await asyncio.sleep(60)
        self._task = asyncio.create_task(loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()


class _NullCtx:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *a):
        return False
