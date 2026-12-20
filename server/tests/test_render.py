import numpy as np
import pytest_asyncio

from elecpaper.epaper import Color, quantize_exact
from elecpaper.render import HtmlRenderer


@pytest_asyncio.fixture(scope="session")
async def renderer():
    r = HtmlRenderer()
    await r.start()
    yield r
    await r.stop()


async def test_render_size_and_pure_palette(renderer):
    img = await renderer.render("base.html", {"title": "測試標題"}, (1200, 1600))
    assert img.size == (1200, 1600)
    idx = quantize_exact(img)
    assert (idx == Color.BLACK).sum() > 500


async def test_render_landscape_size(renderer):
    img = await renderer.render("base.html", {"title": "橫"}, (1600, 1200))
    assert img.size == (1600, 1200)
