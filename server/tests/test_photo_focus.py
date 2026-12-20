"""Choosing which part of a photo shows when its shape differs from the panel."""
import io
import sqlite3
from datetime import date

import numpy as np
import pytest
from PIL import Image

from conftest import make_jpeg
from elecpaper import db, photos
from elecpaper.epaper import Color
from elecpaper.pages import photo as photo_page


def wide_red_left_blue_right() -> bytes:
    img = Image.new("RGB", (1600, 600), (0, 0, 255))
    img.paste((255, 0, 0), (0, 0, 800, 600))
    buf = io.BytesIO(); img.save(buf, "JPEG"); return buf.getvalue()


def share(idx, color):
    return (idx == color).mean()


def test_focus_left_shows_left_side(tmp_path):
    p = tmp_path / "w.jpg"; p.write_bytes(wide_red_left_blue_right())
    left = photo_page.build(p, "portrait", False, date(2026, 12, 20), focus=(0.0, 0.5))
    right = photo_page.build(p, "portrait", False, date(2026, 12, 20), focus=(1.0, 0.5))
    assert share(left, Color.RED) > 0.8 and share(right, Color.BLUE) > 0.8


def test_default_focus_is_center(tmp_path):
    p = tmp_path / "w.jpg"; p.write_bytes(wide_red_left_blue_right())
    mid = photo_page.build(p, "portrait", False, date(2026, 12, 20))
    assert 0.3 < share(mid, Color.RED) < 0.7


def test_new_photo_has_center_focus(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, make_jpeg(300, 200), "a.jpg")
    p = photos.list(db_conn)[0]
    assert p["id"] == pid and p["focus_x"] == 0.5 and p["focus_y"] == 0.5


def test_set_focus_clamps_and_regenerates_preview(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, wide_red_left_blue_right(), "w.jpg")
    before = (tmp_path / "photos" / f"{pid}.preview.png").read_bytes()
    photos.set_focus(db_conn, tmp_path, pid, -3, 0.5, "portrait")
    p = photos.list(db_conn)[0]
    assert p["focus_x"] == 0.0
    assert (tmp_path / "photos" / f"{pid}.preview.png").read_bytes() != before


def test_set_focus_unknown_photo(db_conn, tmp_path):
    with pytest.raises(KeyError):
        photos.set_focus(db_conn, tmp_path, 999, 0.5, 0.5, "portrait")


def test_old_database_gets_focus_columns(tmp_path):
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.execute("create table photos(id integer primary key, filename text, sort integer, created_at text)")
    c.execute("insert into photos(filename, sort, created_at) values('x.jpg', 0, 'now')")
    c.commit(); c.close()
    conn = db.connect(path)
    row = conn.execute("select focus_x, focus_y from photos").fetchone()
    assert tuple(row) == (0.5, 0.5)


def test_version_changes_when_an_id_is_reused(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, make_jpeg(300, 200, color=(255, 0, 0)), "a.jpg")
    v1 = photos.list(db_conn)[0]["version"]
    photos.delete(db_conn, tmp_path, pid)
    pid2 = photos.add(db_conn, tmp_path, make_jpeg(300, 200, color=(0, 0, 255)), "b.jpg")
    assert pid2 == pid                              # sqlite reuses the id…
    assert photos.list(db_conn)[0]["version"] != v1  # …so URLs must carry a version


def test_version_changes_after_focus(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, wide_red_left_blue_right(), "w.jpg")
    v1 = photos.list(db_conn)[0]["version"]
    photos.set_focus(db_conn, tmp_path, pid, 0.0, 0.5, "portrait")
    assert photos.list(db_conn)[0]["version"] != v1
