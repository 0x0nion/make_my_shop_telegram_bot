"""Тесты веб-каталога: CatalogService + API (FastAPI)."""
import hashlib
from pathlib import Path

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from shopcrm_core.db.models.category import Category
from shopcrm_core.db.models.locales import LocaleText
from shopcrm_core.db.models.product import Product
from shopcrm_web.main import create_app
from shopcrm_web.services.catalog_service import CatalogService, normalize_lang
from shopcrm_web.services.telegram_photo import TelegramPhotoService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


@pytest_asyncio.fixture
async def web_app(engine, tmp_path):
    """FastAPI-приложение с тестовой БД и сервисом фото (без lifespan)."""
    app = create_app()
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    app.state.session_factory = factory

    photo_service = TelegramPhotoService(bot_token="123:TEST", media_dir=tmp_path / "media")
    await photo_service.start()
    app.state.photo_service = photo_service

    yield app

    await photo_service.close()


async def _seed_catalog(session: AsyncSession) -> None:
    """Категории (с иерархией) и товары с разной видимостью."""
    session.add_all([
        Category(id=1, name="Drinks"),
        Category(id=2, name="Water", parent_id=1),
        Category(id=3, name="Hidden", is_active=False),
    ])
    session.add_all([
        # Видим: активный, остаток 5
        Product(id=10, name="Cola", price=100, unit="pc", category_id=1, image_id="tg_file_1", stock=5),
        # Невидим: нет остатка
        Product(id=11, name="Water", price=50, unit="pc", category_id=2, stock=0),
        # Невидим: весь остаток заморожен заказами
        Product(id=12, name="Juice", price=150, unit="l", category_id=1, stock=3, reserved=3),
        # Невидим: неактивный
        Product(id=13, name="Tea", price=200, unit="pc", is_active=False, stock=9),
        # Видим: без категории и без фото
        Product(id=14, name="NoCat", price=10, unit="pc", stock=1),
    ])
    await session.commit()


def _cache_path(media_dir: Path, file_id: str, ext: str) -> Path:
    digest = hashlib.sha1(file_id.encode("utf-8")).hexdigest()[:16]
    return media_dir / f"{digest}{ext}"


# --- CatalogService ---


async def test_get_catalog_visible_products_only(session):
    await _seed_catalog(session)
    catalog = await CatalogService(session).get_catalog(lang="en")
    assert [p.id for p in catalog.products] == [10, 14]


async def test_get_catalog_all_active_category_levels(session):
    await _seed_catalog(session)
    catalog = await CatalogService(session).get_catalog()
    # Неактивная категория (id=3) не входит; подкатегория — на месте
    assert [c.id for c in catalog.categories] == [1, 2]
    assert catalog.categories[1].parent_id == 1


async def test_get_catalog_localized_names_with_fallback(session):
    await _seed_catalog(session)
    session.add_all([
        LocaleText(entity_type="product_name", entity_id=10, language_code="ru", text="Кола"),
        LocaleText(entity_type="category_name", entity_id=1, language_code="ru", text="Напитки"),
    ])
    await session.commit()

    service = CatalogService(session)

    ru = await service.get_catalog(lang="ru")
    assert ru.products[0].name == "Кола"
    assert ru.categories[0].name == "Напитки"
    # Без перевода — fallback на базовое имя
    assert ru.products[1].name == "NoCat"

    en = await service.get_catalog(lang="en")
    # Русского перевода для en нет — базовое имя
    assert en.products[0].name == "Cola"


def test_normalize_lang():
    assert normalize_lang("ru") == "ru"
    assert normalize_lang("es") == "es"
    assert normalize_lang("fr") == "en"  # невалидный — дефолт
    assert normalize_lang(None) == "en"


# --- API: /api/catalog ---


async def test_api_catalog(web_app, session):
    await _seed_catalog(session)
    transport = ASGITransport(app=web_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/catalog", params={"lang": "ru"})

    assert res.status_code == 200
    data = res.json()
    assert data["lang"] == "ru"
    assert {c["id"] for c in data["categories"]} == {1, 2}
    assert {p["id"] for p in data["products"]} == {10, 14}

    by_id = {p["id"]: p for p in data["products"]}
    assert by_id[10]["image_url"] == "/photo/10"
    assert by_id[14]["image_url"] is None
    assert by_id[10]["price"] == 100.0
    assert by_id[10]["unit"] == "pc"


async def test_api_catalog_invalid_lang_falls_back_to_default(web_app, session):
    await _seed_catalog(session)
    transport = ASGITransport(app=web_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/catalog", params={"lang": "xx"})

    assert res.status_code == 200
    assert res.json()["lang"] == "en"


# --- API: /photo/{product_id} ---


async def test_photo_404_without_image_or_product(web_app, session):
    await _seed_catalog(session)
    transport = ASGITransport(app=web_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/photo/14")).status_code == 404  # нет image_id
        assert (await client.get("/photo/999")).status_code == 404  # нет товара


async def test_photo_served_from_disk_cache(web_app, session, tmp_path):
    await _seed_catalog(session)
    media_dir = tmp_path / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    _cache_path(media_dir, "tg_file_1", ".jpg").write_bytes(b"CACHED_JPEG")

    transport = ASGITransport(app=web_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/photo/10")

    assert res.status_code == 200
    assert res.content == b"CACHED_JPEG"
    assert res.headers["content-type"] == "image/jpeg"


async def test_photo_downloaded_from_telegram_and_cached(web_app, session, tmp_path, monkeypatch):
    await _seed_catalog(session)
    service = web_app.state.photo_service

    class _FakeResponse:
        content = b"PHOTO_BYTES"

        def json(self):
            return {"ok": True, "result": {"file_path": "photos/abc.jpg"}}

        def raise_for_status(self):
            pass

    class _FakeClient:
        def __init__(self):
            self.get_urls: list[str] = []

        async def post(self, url, data=None):
            return _FakeResponse()

        async def get(self, url):
            self.get_urls.append(url)
            return _FakeResponse()

        async def aclose(self):
            pass

    fake = _FakeClient()
    monkeypatch.setattr(service, "_client", fake)

    transport = ASGITransport(app=web_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/photo/10")

    assert res.status_code == 200
    assert res.content == b"PHOTO_BYTES"
    assert res.headers["content-type"] == "image/jpeg"
    # Скачивание шло через api.telegram.org (токен — только на сервере)
    assert fake.get_urls == ["https://api.telegram.org/file/bot123:TEST/photos/abc.jpg"]
    # Файл сохранён в disk-кэш
    assert _cache_path(tmp_path / "media", "tg_file_1", ".jpg").exists()

