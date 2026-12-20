from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from . import db
from fastapi.staticfiles import StaticFiles

from .api_app import router as app_router
from .api_device import router as device_router
from .config import Settings
from .epaper import quantize_exact
from .frames import FrameStore
from .pages import testpattern
from .render import HtmlRenderer
from .scheduler import Runner


def create_app(settings: Settings, start_background: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_background:
            renderer = HtmlRenderer()
            await renderer.start()
            runner = Runner(app.state.conn, app.state.store, renderer, settings)
            app.state.runner = runner
            app.state.on_button = runner.on_button
            runner.start()
        yield
        if start_background:
            await runner.stop()
            await renderer.stop()

    app = FastAPI(title="elec-paper", lifespan=lifespan)
    app.state.settings = settings
    app.state.conn = db.connect(settings.data_dir / "elecpaper.db")
    app.state.store = FrameStore(settings.data_dir)
    app.state.last_poll = None
    app.state.on_button = lambda name: None
    app.include_router(device_router)
    app.include_router(app_router)
    web = Path(__file__).parent.parent / "web"
    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    if start_background and app.state.store.current() is None:
        app.state.store.set(quantize_exact(testpattern.build("portrait")), "test")
    return app


def main() -> None:
    settings = Settings()
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
