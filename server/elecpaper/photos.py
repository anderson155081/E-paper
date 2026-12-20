"""Photo uploads: normalise, store, preview, and rotation order."""
import hashlib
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


def _write_preview(d: Path, pid: int, focus: tuple[float, float], orientation: str) -> None:
    (d / f"{pid}.preview.png").write_bytes(
        preview_png(photo_page.build(d / f"{pid}.jpg", orientation, False, datetime.now(TZ).date(), focus)))


def add(conn: sqlite3.Connection, data_dir: Path, upload: bytes, filename: str,
        orientation: str = "portrait") -> int:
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
    _write_preview(d, pid, (0.5, 0.5), orientation)
    return pid


def focus(conn: sqlite3.Connection, photo_id: int) -> tuple[float, float]:
    row = conn.execute("select focus_x, focus_y from photos where id=?", (photo_id,)).fetchone()
    if row is None:
        raise KeyError(photo_id)
    return (row[0] if row[0] is not None else 0.5, row[1] if row[1] is not None else 0.5)


def set_focus(conn: sqlite3.Connection, data_dir: Path, photo_id: int, fx: float, fy: float,
              orientation: str) -> None:
    focus(conn, photo_id)  # raises KeyError for an unknown photo
    fx, fy = (min(1.0, max(0.0, float(v))) for v in (fx, fy))
    conn.execute("update photos set focus_x=?, focus_y=? where id=?", (fx, fy, photo_id))
    _write_preview(_dir(data_dir), photo_id, (fx, fy), orientation)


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
    rows = [dict(r) for r in conn.execute(
        "select id, filename, sort, created_at, focus_x, focus_y from photos order by sort, id")]
    for r in rows:
        # Changes whenever the picture or its crop changes (ids can be reused after a delete),
        # so the app can put it in image URLs and never show a stale cached image.
        r["version"] = hashlib.sha1(f"{r['created_at']}|{r['focus_x']}|{r['focus_y']}".encode()).hexdigest()[:10]
    return rows


def next_id(conn: sqlite3.Connection, current_id: int | None) -> int | None:
    ids = [r["id"] for r in list(conn)]
    if not ids:
        return None
    if current_id not in ids:
        return ids[0]
    return ids[(ids.index(current_id) + 1) % len(ids)]
