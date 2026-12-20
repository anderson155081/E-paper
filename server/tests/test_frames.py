import numpy as np

from elecpaper.frames import FrameStore


def test_store_empty_initially(tmp_path):
    assert FrameStore(tmp_path).current() is None


def test_store_survives_restart(tmp_path):
    a = FrameStore(tmp_path)
    f = a.set(np.ones((1600, 1200), np.uint8), "x")
    b = FrameStore(tmp_path).current()
    assert b.hash == f.hash and b.page == "x" and len(b.data) == 960_000
