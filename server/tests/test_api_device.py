import json

from elecpaper.epaper import quantize_exact
from elecpaper.pages import testpattern


def test_frame_204_when_empty(client):
    assert client.get("/api/device/frame").status_code == 204


def test_frame_200_then_304(client, store):
    f = store.set(quantize_exact(testpattern.build("portrait")), "test")
    r = client.get("/api/device/frame?have=")
    assert r.status_code == 200 and len(r.content) == 960_000
    assert r.headers["X-Frame-Hash"] == f.hash
    assert r.headers["X-Next-Poll"] == "30"
    assert r.headers["Content-Length"] == "960000"
    assert client.get(f"/api/device/frame?have={f.hash}").status_code == 304


def test_status_is_stored(client, conn):
    r = client.post("/api/device/status", json={"fw": "0.1", "rssi": -60, "last_refresh_ms": 25000, "reset_reason": "poweron"})
    assert r.status_code == 204
    assert json.loads(conn.execute("select payload from device_status").fetchone()[0])["rssi"] == -60


def test_button_accepted(client):
    assert client.post("/api/device/button", json={"button": "next"}).status_code == 204
    assert client.post("/api/device/button", json={"button": "bogus"}).status_code == 422


def test_testpattern_landscape_is_native(client):
    assert testpattern.build("landscape").size == (1200, 1600)
