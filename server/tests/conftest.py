import pytest
from fastapi.testclient import TestClient

from elecpaper import db
from elecpaper.config import Settings
from elecpaper.frames import FrameStore
from elecpaper.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, cwa_api_key="", moenv_api_key="")


@pytest.fixture
def app(settings):
    return create_app(settings, start_background=False)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def store(app):
    return app.state.store


@pytest.fixture
def conn(app):
    return app.state.conn
