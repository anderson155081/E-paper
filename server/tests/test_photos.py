from datetime import date

import numpy as np
import pytest
from PIL import Image

from conftest import make_jpeg
from elecpaper import photos
from elecpaper.epaper import Color
from elecpaper.pages import photo as photo_page


def test_add_heic(db_conn, tmp_path, heic_bytes):
    pid = photos.add(db_conn, tmp_path, heic_bytes, "IMG_0001.HEIC")
    assert (tmp_path / "photos" / f"{pid}.jpg").exists()
    assert (tmp_path / "photos" / f"{pid}.preview.png").exists()


def test_exif_rotation_applied(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, make_jpeg(400, 200, exif_orientation=6), "a.jpg")
    assert Image.open(tmp_path / "photos" / f"{pid}.jpg").size == (200, 400)


def test_huge_photo_downscaled(db_conn, tmp_path):
    pid = photos.add(db_conn, tmp_path, make_jpeg(8000, 6000), "big.jpg")
    assert max(Image.open(tmp_path / "photos" / f"{pid}.jpg").size) == 2400


def test_rejects_non_image(db_conn, tmp_path):
    with pytest.raises(ValueError):
        photos.add(db_conn, tmp_path, b"not an image", "x.jpg")


def test_next_id_cycles(db_conn, tmp_path):
    assert photos.next_id(db_conn, None) is None
    ids = [photos.add(db_conn, tmp_path, make_jpeg(100, 100), f"{i}.jpg") for i in range(3)]
    assert photos.next_id(db_conn, None) == ids[0]
    assert photos.next_id(db_conn, ids[0]) == ids[1]
    assert photos.next_id(db_conn, ids[2]) == ids[0]


def test_reorder_and_delete(db_conn, tmp_path):
    a, b = (photos.add(db_conn, tmp_path, make_jpeg(100, 100), f"{i}.jpg") for i in range(2))
    photos.reorder(db_conn, [b, a])
    assert [p["id"] for p in photos.list(db_conn)] == [b, a]
    photos.delete(db_conn, tmp_path, b)
    assert [p["id"] for p in photos.list(db_conn)] == [a]
    assert not (tmp_path / "photos" / f"{b}.jpg").exists()


def test_build_photo_page_shape(tmp_path):
    p = tmp_path / "s.jpg"
    p.write_bytes(make_jpeg(3000, 2000))
    idx = photo_page.build(p, "portrait", False, date(2026, 12, 20))
    assert idx.shape == (1600, 1200)


def test_build_photo_page_with_date_label(tmp_path):
    p = tmp_path / "s.jpg"
    p.write_bytes(make_jpeg(1200, 1600, color=(30, 120, 200)))
    without = photo_page.build(p, "portrait", False, date(2026, 12, 20))
    with_date = photo_page.build(p, "portrait", True, date(2026, 12, 20))
    corner = (slice(1450, 1600), slice(800, 1200))
    assert (with_date[corner] == Color.WHITE).sum() > (without[corner] == Color.WHITE).sum() + 1000
