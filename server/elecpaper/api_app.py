import asyncio
import json
import re
from datetime import datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator

from . import db, photos
from .data import symbols as load_symbols
from .frames import TZ
from .scheduler import Slot, display_settings, load_slots, save_slots

router = APIRouter(prefix="/api/app")
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class Push(BaseModel):
    page: Literal["photo", "weather", "stocks", "test"]


class Order(BaseModel):
    ids: list[int]


class Focus(BaseModel):
    focus_x: float = Field(ge=0, le=1)
    focus_y: float = Field(ge=0, le=1)


class Symbol(BaseModel):
    market: Literal["tw", "us", "crypto"]
    code: str = Field(min_length=1, max_length=12)
    name: str = Field(min_length=1, max_length=20)
    quantity: float = Field(ge=0)


class SlotIn(BaseModel):
    start: str
    end: str
    weekdays: list[int]
    page: Literal["photo", "weather", "stocks", "quiet"]

    @field_validator("start", "end")
    @classmethod
    def hhmm(cls, v: str) -> str:
        if not HHMM.match(v):
            raise ValueError("時間格式應為 HH:MM")
        return v

    @field_validator("weekdays")
    @classmethod
    def days(cls, v: list[int]) -> list[int]:
        if not v or any(d not in range(7) for d in v):
            raise ValueError("星期需為 0–6")
        return sorted(set(v))


class DisplaySettings(BaseModel):
    orientation: Literal["portrait", "landscape"]
    photo_interval_hours: float = Field(gt=0, le=48)
    show_date: bool
    min_gap_minutes: int = Field(ge=10, le=720)
    manual_hold_minutes: int = Field(default=60, ge=0, le=1440)


@router.get("/status")
def status(request: Request) -> dict:
    st = request.app.state
    f = st.store.current()
    row = st.conn.execute("select payload, seen_at from device_status where id=1").fetchone()
    payload = json.loads(row["payload"]) if row else {}
    last = st.last_poll
    return {
        "server_time": datetime.now(TZ).isoformat(),
        "current": {"page": f.page, "hash": f.hash, "created_at": f.created_at.isoformat()} if f else None,
        "device": {"online": bool(last and datetime.now(TZ) - last < timedelta(seconds=90)),
                   "seen_at": last.isoformat() if last else (row["seen_at"] if row else None),
                   "rssi": payload.get("rssi"), "last_refresh_ms": payload.get("last_refresh_ms"),
                   "fw": payload.get("fw")},
    }


@router.get("/preview.png")
def preview(request: Request) -> Response:
    f = request.app.state.store.current()
    if not f:
        raise HTTPException(404, "牆上還沒有畫面")
    return Response(f.preview, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/push", status_code=202)
async def push(request: Request, body: Push) -> dict:
    await request.app.state.runner.push(body.page)
    return {"page": body.page}


@router.get("/photos")
def list_photos(request: Request) -> list[dict]:
    return photos.list(request.app.state.conn)


@router.post("/photos")
async def upload(request: Request, files: list[UploadFile]) -> dict:
    st = request.app.state
    added = []
    for f in files:
        try:
            added.append(await asyncio.to_thread(photos.add, st.conn, st.settings.data_dir, await f.read(),
                                                 f.filename or "photo", display_settings(st.conn)["orientation"]))
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    return {"added": added}


@router.delete("/photos/{photo_id}", status_code=204)
def delete_photo(request: Request, photo_id: int) -> None:
    photos.delete(request.app.state.conn, request.app.state.settings.data_dir, photo_id)


@router.post("/photos/order", status_code=204)
def order(request: Request, body: Order) -> None:
    photos.reorder(request.app.state.conn, body.ids)


@router.get("/photos/{photo_id}/preview.png")
def photo_preview(request: Request, photo_id: int) -> Response:
    p = request.app.state.settings.data_dir / "photos" / f"{photo_id}.preview.png"
    if not p.exists():
        raise HTTPException(404, "找不到這張照片")
    return Response(p.read_bytes(), media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.get("/photos/{photo_id}/image.jpg")
def photo_image(request: Request, photo_id: int) -> Response:
    p = photos.path(request.app.state.settings.data_dir, photo_id)
    if not p.exists():
        raise HTTPException(404, "找不到這張照片")
    return Response(p.read_bytes(), media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@router.patch("/photos/{photo_id}", status_code=204)
async def set_photo_focus(request: Request, photo_id: int, body: Focus) -> None:
    st = request.app.state
    try:
        await asyncio.to_thread(photos.set_focus, st.conn, st.settings.data_dir, photo_id, body.focus_x,
                                body.focus_y, display_settings(st.conn)["orientation"])
    except KeyError:
        raise HTTPException(404, "找不到這張照片") from None


@router.post("/photos/{photo_id}/push", status_code=202)
async def push_photo(request: Request, photo_id: int) -> dict:
    await request.app.state.runner.push("photo", photo_id=photo_id)
    return {"page": "photo"}


@router.get("/symbols")
def get_symbols(request: Request) -> list[dict]:
    return load_symbols(request.app.state.conn)


@router.put("/symbols", status_code=204)
def put_symbols(request: Request, body: list[Symbol]) -> None:
    conn = request.app.state.conn
    with db.transaction(conn):
        conn.execute("delete from symbols")
        for i, s in enumerate(body):
            conn.execute("insert into symbols(market, code, name, quantity, sort) values(?,?,?,?,?)",
                         (s.market, s.code.upper() if s.market != "tw" else s.code, s.name, s.quantity, i))
        db.set_setting(conn, "symbols_seeded", True)


@router.get("/schedule")
def get_schedule(request: Request) -> list[dict]:
    return [{"start": s.start.strftime("%H:%M"), "end": s.end.strftime("%H:%M"),
             "weekdays": sorted(s.weekdays), "page": s.page} for s in load_slots(request.app.state.conn)]


@router.put("/schedule", status_code=204)
def put_schedule(request: Request, body: list[SlotIn]) -> None:
    save_slots(request.app.state.conn, [Slot(time.fromisoformat(s.start), time.fromisoformat(s.end),
                                             set(s.weekdays), s.page) for s in body])


@router.get("/settings")
def get_settings(request: Request) -> dict:
    return display_settings(request.app.state.conn)


@router.put("/settings", status_code=204)
def put_settings(request: Request, body: DisplaySettings) -> None:
    db.set_setting(request.app.state.conn, "display", body.model_dump())
