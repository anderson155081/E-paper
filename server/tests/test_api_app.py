from datetime import datetime, timedelta

import pytest

from conftest import make_jpeg
from elecpaper.frames import TZ


@pytest.fixture
def app_client(app, renderer, settings):
    from fastapi.testclient import TestClient

    from elecpaper.scheduler import Runner
    app.state.runner = Runner(app.state.conn, app.state.store, renderer, settings, fetch=False)
    app.state.on_button = app.state.runner.on_button
    from conftest import login
    with TestClient(app) as c:
        yield login(c)


def test_status_offline_then_online(app_client, app):
    s = app_client.get("/api/app/status").json()
    assert s["device"]["online"] is False and s["current"] is None
    app_client.get("/api/device/frame")
    assert app_client.get("/api/app/status").json()["device"]["online"] is True
    app.state.last_poll = datetime.now(TZ) - timedelta(seconds=120)
    assert app_client.get("/api/app/status").json()["device"]["online"] is False


def test_push_and_preview(app_client):
    assert app_client.post("/api/app/push", json={"page": "test"}).status_code == 202
    assert app_client.get("/api/app/status").json()["current"]["page"] == "test"
    r = app_client.get("/api/app/preview.png")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"


def test_push_rejects_unknown_page(app_client):
    assert app_client.post("/api/app/push", json={"page": "nope"}).status_code == 422


def test_photos_upload_list_preview_push_delete(app_client):
    files = [("files", ("a.jpg", make_jpeg(300, 400), "image/jpeg")), ("files", ("b.jpg", make_jpeg(400, 300), "image/jpeg"))]
    r = app_client.post("/api/app/photos", files=files)
    assert r.status_code == 200 and len(r.json()["added"]) == 2
    ids = [p["id"] for p in app_client.get("/api/app/photos").json()]
    assert len(ids) == 2
    assert app_client.get(f"/api/app/photos/{ids[0]}/preview.png").status_code == 200
    assert app_client.post("/api/app/photos/order", json={"ids": ids[::-1]}).status_code == 204
    assert [p["id"] for p in app_client.get("/api/app/photos").json()] == ids[::-1]
    assert app_client.post(f"/api/app/photos/{ids[0]}/push").status_code == 202
    assert app_client.get("/api/app/status").json()["current"]["page"] == "photo"
    assert app_client.delete(f"/api/app/photos/{ids[0]}").status_code == 204
    assert len(app_client.get("/api/app/photos").json()) == 1


def test_photo_upload_rejects_non_image(app_client):
    r = app_client.post("/api/app/photos", files=[("files", ("x.jpg", b"nope", "image/jpeg"))])
    assert r.status_code == 400 and r.json()["detail"] == "不支援的檔案格式"


def test_symbols_roundtrip(app_client):
    body = [{"market": "tw", "code": "2330", "name": "台積電", "quantity": 1000},
            {"market": "us", "code": "AAPL", "name": "AAPL", "quantity": 0}]
    assert app_client.put("/api/app/symbols", json=body).status_code == 204
    assert app_client.get("/api/app/symbols").json() == body
    assert app_client.put("/api/app/symbols", json=[{"market": "jp", "code": "x", "name": "x", "quantity": 0}]).status_code == 422


def test_schedule_roundtrip_and_validation(app_client):
    body = [{"start": "07:00", "end": "09:00", "weekdays": [0, 1, 2, 3, 4, 5, 6], "page": "weather"}]
    assert app_client.put("/api/app/schedule", json=body).status_code == 204
    assert app_client.get("/api/app/schedule").json() == body
    bad = [{**body[0], "start": "25:00"}]
    assert app_client.put("/api/app/schedule", json=bad).status_code == 422
    assert app_client.put("/api/app/schedule", json=[{**body[0], "page": "x"}]).status_code == 422


def test_settings_roundtrip(app_client):
    s = app_client.get("/api/app/settings").json()
    assert s["orientation"] == "portrait" and s["manual_hold_minutes"] == 60
    s.update(orientation="landscape", show_date=True)
    assert app_client.put("/api/app/settings", json=s).status_code == 204
    assert app_client.get("/api/app/settings").json()["orientation"] == "landscape"
    assert app_client.put("/api/app/settings", json={**s, "orientation": "sideways"}).status_code == 422
