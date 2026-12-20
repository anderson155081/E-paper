import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from .frames import TZ

router = APIRouter(prefix="/api/device")


class Status(BaseModel):
    fw: str = ""
    rssi: int = 0
    last_refresh_ms: int = 0
    reset_reason: str = ""


class Button(BaseModel):
    button: Literal["next", "refresh"]


def _touch(request: Request) -> None:
    request.app.state.last_poll = datetime.now(TZ)


@router.get("/frame")
def frame(request: Request, have: str = "") -> Response:
    _touch(request)
    f = request.app.state.store.current()
    poll = str(request.app.state.settings.poll_seconds)
    if f is None:
        return Response(status_code=204, headers={"X-Next-Poll": poll})
    if have == f.hash:
        return Response(status_code=304, headers={"X-Frame-Hash": f.hash, "X-Next-Poll": poll})
    return Response(f.data, media_type="application/octet-stream",
                    headers={"X-Frame-Hash": f.hash, "X-Next-Poll": poll})


@router.post("/status", status_code=204)
def status(request: Request, body: Status) -> None:
    _touch(request)
    request.app.state.conn.execute(
        "insert into device_status(id,payload,seen_at) values(1,?,?) "
        "on conflict(id) do update set payload=excluded.payload, seen_at=excluded.seen_at",
        (json.dumps(body.model_dump()), datetime.now(TZ).isoformat()))


@router.post("/button", status_code=204)
async def button(request: Request, body: Button) -> None:
    _touch(request)
    result = request.app.state.on_button(body.button)
    if hasattr(result, "__await__"):
        await result
