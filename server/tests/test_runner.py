from datetime import datetime

import pytest

from conftest import make_jpeg
from elecpaper import photos
from elecpaper.scheduler import TZ, Runner


@pytest.fixture
async def runner(app, renderer, settings):
    r = Runner(app.state.conn, app.state.store, renderer, settings, fetch=False)
    return r


async def test_runner_push_at_night_builds_frame(runner, store):
    await runner.push("weather", now=datetime(2026, 12, 21, 23, 30, tzinfo=TZ))
    assert store.current().page == "weather"


async def test_push_photo_without_photos_shows_placeholder(runner, store):
    await runner.push("photo")
    assert store.current().page == "photo"


async def test_button_next_cycles(runner, store, conn, settings):
    photos.add(conn, settings.data_dir, make_jpeg(300, 400), "a.jpg")
    await runner.push("photo")
    seen = []
    for _ in range(3):
        await runner.on_button("next")
        seen.append(store.current().page)
    assert seen == ["weather", "stocks", "photo"]


async def test_tick_respects_quiet(runner, store):
    await runner.tick(datetime(2026, 12, 21, 23, 30, tzinfo=TZ))
    assert store.current() is None
