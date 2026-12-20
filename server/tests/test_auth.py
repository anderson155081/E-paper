import pytest

from elecpaper.auth import LoginLimiter, sign_session, verify_session
from elecpaper.config import Settings
from elecpaper.main import create_app


def test_app_api_requires_login(anon):
    r = anon.get("/api/app/status")
    assert r.status_code == 401 and r.json()["detail"] == "請先登入"


def test_static_app_needs_no_login(anon):
    assert anon.get("/").status_code == 200
    assert anon.get("/app.js").status_code == 200


def test_wrong_password(anon):
    r = anon.post("/api/app/login", json={"password": "x"})
    assert r.status_code == 401 and r.json()["detail"] == "密碼不對"


def test_login_then_access(anon):
    assert anon.post("/api/app/login", json={"password": "pw"}).status_code == 204
    assert "ep_session" in anon.cookies
    assert anon.get("/api/app/status").status_code == 200


def test_logout(anon):
    anon.post("/api/app/login", json={"password": "pw"})
    assert anon.post("/api/app/logout").status_code == 204
    assert anon.get("/api/app/status").status_code == 401


@pytest.mark.parametrize("bad", ["", "abc", "1.2.3", "99999999999.deadbeef"])
def test_garbage_cookie(anon, bad):
    anon.cookies.set("ep_session", bad)
    assert anon.get("/api/app/status").status_code == 401


def test_tampered_cookie(anon):
    anon.post("/api/app/login", json={"password": "pw"})
    good = anon.cookies["ep_session"]
    anon.cookies.clear()
    anon.cookies.set("ep_session", good[:-1] + ("0" if good[-1] != "0" else "1"))
    assert anon.get("/api/app/status").status_code == 401


def test_session_expiry():
    tok = sign_session("s", 100)
    assert verify_session("s", tok, now=99)
    assert not verify_session("s", tok, now=101)
    assert not verify_session("other", tok, now=99)
    assert not verify_session("s", None, now=0)


def test_lockout_after_five_failures(anon):
    for _ in range(5):
        assert anon.post("/api/app/login", json={"password": "x"}).status_code == 401
    r = anon.post("/api/app/login", json={"password": "pw"})
    assert r.status_code == 429 and r.json()["detail"] == "嘗試太多次，請 10 分鐘後再試"


def test_limiter_window():
    lim = LoginLimiter(max_fail=2, window=600)
    lim.fail("1.1.1.1", 0); lim.fail("1.1.1.1", 1)
    assert lim.blocked("1.1.1.1", 2) and not lim.blocked("2.2.2.2", 2)
    assert not lim.blocked("1.1.1.1", 700)


def test_successful_login_resets_failures(anon):
    for _ in range(4):
        anon.post("/api/app/login", json={"password": "x"})
    assert anon.post("/api/app/login", json={"password": "pw"}).status_code == 204
    for _ in range(4):
        anon.post("/api/app/login", json={"password": "x"})
    assert anon.post("/api/app/login", json={"password": "pw"}).status_code == 204


def test_device_requires_token(anon):
    assert anon.get("/api/device/frame").status_code == 401
    r = anon.get("/api/device/frame", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json()["detail"] == "裝置金鑰錯誤"
    assert anon.get("/api/device/frame", headers={"Authorization": "Bearer tok"}).status_code in (200, 204)


def test_app_cookie_does_not_unlock_device_api(anon):
    anon.post("/api/app/login", json={"password": "pw"})
    assert anon.get("/api/device/frame").status_code == 401


def test_cookie_not_secure_on_http(anon):
    r = anon.post("/api/app/login", json={"password": "pw"})
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc and "secure" not in sc


def test_cookie_secure_on_https(app):
    from fastapi.testclient import TestClient
    with TestClient(app, base_url="https://testserver") as c:
        assert "secure" in c.post("/api/app/login", json={"password": "pw"}).headers["set-cookie"].lower()


def test_missing_secrets_refuse_start(tmp_path):
    with pytest.raises(SystemExit):
        create_app(Settings(_env_file=None, data_dir=tmp_path), start_background=False)


def test_app_from_env(tmp_path, monkeypatch):
    from elecpaper.main import app_from_env
    for k, v in {"APP_PASSWORD": "pw", "DEVICE_TOKEN": "tok", "SESSION_SECRET": "x" * 32,
                 "DATA_DIR": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.chdir(tmp_path)
    assert app_from_env(start_background=False).title == "elec-paper"
