from datetime import datetime

from elecpaper.frames import TZ
from elecpaper.pages import weather as page
from elecpaper.sources.aqi import Aqi

NOW = datetime(2026, 12, 21, 7, 0, tzinfo=TZ)


def test_aqi_color_boundaries():
    assert page.aqi_color(50) == "green"
    assert page.aqi_color(51) == "yellow"
    assert page.aqi_color(100) == "yellow"
    assert page.aqi_color(101) == "red"


async def test_build_without_data_does_not_raise(renderer):
    idx = await page.build(renderer, None, None, None, NOW, "portrait")
    assert idx.shape == (1600, 1200)


async def test_build_with_sample(renderer):
    w, a, s = page.sample(NOW)
    assert isinstance(a, Aqi)
    idx = await page.build(renderer, w, a, s, NOW, "landscape")
    assert idx.shape == (1600, 1200)
