import pytest
from fastapi.testclient import TestClient

from elecpaper import db
from elecpaper.config import Settings
from elecpaper.frames import FrameStore
from elecpaper.main import create_app


SECRETS = dict(app_password="pw", device_token="tok", session_secret="s" * 32)


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path, cwa_api_key="", **SECRETS)


@pytest.fixture
def app(settings):
    return create_app(settings, start_background=False)


def login(c: TestClient) -> TestClient:
    """Log the phone app in and give the client the board's device token."""
    c.headers["Authorization"] = "Bearer tok"
    assert c.post("/api/app/login", json={"password": "pw"}).status_code == 204
    return c


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield login(c)


@pytest.fixture
def anon(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def store(app):
    return app.state.store


@pytest.fixture
def conn(app):
    return app.state.conn


import io as _io

from PIL import Image as _Image


def make_jpeg(w: int, h: int, color=(200, 80, 40), exif_orientation: int | None = None) -> bytes:
    img = _Image.new("RGB", (w, h), color)
    buf = _io.BytesIO()
    if exif_orientation:
        exif = _Image.Exif()
        exif[0x0112] = exif_orientation
        img.save(buf, "JPEG", exif=exif)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def heic_bytes():
    import pillow_heif
    pillow_heif.register_heif_opener()
    buf = _io.BytesIO()
    _Image.new("RGB", (640, 480), (30, 120, 200)).save(buf, "HEIF")
    return buf.getvalue()


@pytest.fixture
def db_conn(tmp_path):
    return db.connect(tmp_path / "t.db")


import pytest_asyncio

from elecpaper.render import HtmlRenderer


@pytest_asyncio.fixture(scope="session")
async def renderer():
    r = HtmlRenderer()
    await r.start()
    yield r
    await r.stop()


@pytest.fixture
def settings_obj(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path, cwa_api_key="", **SECRETS)
