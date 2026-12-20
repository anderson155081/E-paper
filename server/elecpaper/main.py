from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from . import db
from .auth import LoginLimiter, require_app, require_device
from .auth import router as auth_router

from .api_app import router as app_router
from .api_device import router as device_router
from .config import Settings
from .epaper import quantize_exact
from .frames import FrameStore
from .pages import testpattern
from .render import HtmlRenderer
from .scheduler import Runner


def create_app(settings: Settings, start_background: bool = True) -> FastAPI:
    missing = [k for k in ("app_password", "device_token", "session_secret") if not getattr(settings, k)]
    if missing:
        raise SystemExit(f"缺少登入設定 {', '.join(k.upper() for k in missing)}。請執行 ./run.sh（會自動產生並寫入 .env）。")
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
    app.state.login_limiter = LoginLimiter()
    app.include_router(auth_router)
    app.include_router(device_router, dependencies=[Depends(require_device)])
    app.include_router(app_router, dependencies=[Depends(require_app)])
    web = Path(__file__).parent.parent / "web"
    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    if start_background and app.state.store.current() is None:
        app.state.store.set(quantize_exact(testpattern.build("portrait")), "test")
    return app


def app_from_env(start_background: bool = True) -> FastAPI:
    """uvicorn factory for production: uvicorn elecpaper.main:app_from_env --factory"""
    return create_app(Settings(), start_background=start_background)


def main() -> None:
    settings = Settings()
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
