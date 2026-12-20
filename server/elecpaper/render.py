"""Render Jinja2 HTML templates to images with a long-lived headless Chromium."""
import asyncio
import io
import tempfile
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image
from playwright.async_api import Browser, Playwright, async_playwright

from .epaper import PURE_RGB, Color

PKG = Path(__file__).parent
TEMPLATES = PKG / "pages" / "templates"
FONTS = PKG / "fonts"


def _css_vars() -> dict[str, str]:
    return {c.name.lower(): "#%02x%02x%02x" % PURE_RGB[c] for c in Color}


class HtmlRenderer:
    def __init__(self) -> None:
        self.env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape())
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._lock = asyncio.Lock()
        self._tmp = Path(tempfile.mkdtemp(prefix="elecpaper-render-"))

    async def start(self) -> None:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(args=["--font-render-hinting=none"])

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    async def render(self, template: str, ctx: dict, size: tuple[int, int]) -> Image.Image:
        html = self.env.get_template(template).render(
            **ctx, colors=_css_vars(), fonts_url=FONTS.as_uri(), width=size[0], height=size[1])
        async with self._lock:
            path = self._tmp / "page.html"
            path.write_text(html, encoding="utf-8")
            if self._browser is None or not self._browser.is_connected():
                self._browser = await self._pw.chromium.launch(args=["--font-render-hinting=none"])
            page = await self._browser.new_page(viewport={"width": size[0], "height": size[1]},
                                                device_scale_factor=1)
            try:
                await page.goto(path.as_uri())
                await page.evaluate("document.fonts.ready")
                png = await page.screenshot(type="png")
            finally:
                await page.close()
        return Image.open(io.BytesIO(png)).convert("RGB")
