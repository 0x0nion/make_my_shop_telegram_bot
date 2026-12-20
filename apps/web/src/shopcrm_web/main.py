"""Точка входа веб-приложения SHOPCRM (FastAPI).

Запуск: ``uvicorn shopcrm_web.main:app --host 0.0.0.0 --port 8000``
(адрес/порт по умолчанию берутся из ``WEB_HOST`` / ``WEB_PORT``).
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from shopcrm_core.db.connection import create_engine, create_session_factory, init_db

from shopcrm_web.api.catalog import router as catalog_router
from shopcrm_web.api.photo import router as photo_router
from shopcrm_web.config import config
from shopcrm_web.services.telegram_photo import TelegramPhotoService

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ресурсы приложения: движок БД, фабрика сессий, сервис фото."""
    engine = create_engine(config.DATABASE_URL, echo=config.DEBUG)
    await init_db(engine)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    photo_service = TelegramPhotoService(
        bot_token=config.BOT_TOKEN.get_secret_value(),
        media_dir=Path(config.WEB_MEDIA_DIR),
    )
    await photo_service.start()
    app.state.photo_service = photo_service

    yield

    await photo_service.close()
    await engine.dispose()


def create_app() -> FastAPI:
    """Сборка FastAPI-приложения (роутеры + статика + главная страница)."""
    app = FastAPI(title="SHOPCRM Web", lifespan=lifespan)
    app.include_router(catalog_router)
    app.include_router(photo_router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
