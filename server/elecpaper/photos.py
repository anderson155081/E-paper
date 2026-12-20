"""Photo uploads: normalise, store, preview, and rotation order."""
import io
import sqlite3
from datetime import datetime
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from .epaper import preview_png
from .frames import TZ
from .pages import photo as photo_page

pillow_heif.register_heif_opener()
MAX_EDGE = 2400


def _dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "photos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def add(conn: sqlite3.Connection, data_dir: Path, upload: bytes, filename: str) -> int:
    try:
        img = Image.open(io.BytesIO(upload))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError("不支援的檔案格式") from e
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    sort = conn.execute("select coalesce(max(sort), -1) + 1 from photos").fetchone()[0]
    pid = conn.execute("insert into photos(filename, sort, created_at) values(?,?,?)",
                       (filename, sort, datetime.now(TZ).isoformat())).lastrowid
    d = _dir(data_dir)
    img.save(d / f"{pid}.jpg", "JPEG", quality=92)
    (d / f"{pid}.preview.png").write_bytes(
        preview_png(photo_page.build(d / f"{pid}.jpg", "portrait", False, datetime.now(TZ).date())))
    return pid


def path(data_dir: Path, photo_id: int) -> Path:
    return _dir(data_dir) / f"{photo_id}.jpg"


def delete(conn: sqlite3.Connection, data_dir: Path, photo_id: int) -> None:
    conn.execute("delete from photos where id=?", (photo_id,))
    for suffix in (".jpg", ".preview.png"):
        (_dir(data_dir) / f"{photo_id}{suffix}").unlink(missing_ok=True)


def reorder(conn: sqlite3.Connection, ids: list[int]) -> None:
    for i, pid in enumerate(ids):
        conn.execute("update photos set sort=? where id=?", (i, pid))


def list(conn: sqlite3.Connection) -> list[dict]:  # noqa: A001 - name fixed by plan interface
    return [dict(r) for r in conn.execute("select id, filename, sort, created_at from photos order by sort, id")]


def next_id(conn: sqlite3.Connection, current_id: int | None) -> int | None:
    ids = [r["id"] for r in list(conn)]
    if not ids:
        return None
    if current_id not in ids:
        return ids[0]
    return ids[(ids.index(current_id) + 1) % len(ids)]
