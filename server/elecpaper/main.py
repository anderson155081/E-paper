from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from . import db
from .api_device import router as device_router
from .config import Settings
from .epaper import quantize_exact
from .frames import FrameStore
from .pages import testpattern


def create_app(settings: Settings, start_background: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield

    app = FastAPI(title="elec-paper", lifespan=lifespan)
    app.state.settings = settings
    app.state.conn = db.connect(settings.data_dir / "elecpaper.db")
    app.state.store = FrameStore(settings.data_dir)
    app.state.last_poll = None
    app.state.on_button = lambda name: None
    app.include_router(device_router)
    if start_background and app.state.store.current() is None:
        app.state.store.set(quantize_exact(testpattern.build("portrait")), "test")
    return app


def main() -> None:
    settings = Settings()
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
