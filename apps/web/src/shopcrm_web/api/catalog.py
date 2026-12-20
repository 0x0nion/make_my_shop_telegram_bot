"""API каталога: GET /api/catalog."""

from fastapi import APIRouter, Request

from shopcrm_web.services.catalog_service import CatalogService

router = APIRouter()


@router.get("/api/catalog")
async def get_catalog(request: Request, lang: str | None = None):
    """Каталог: активные категории + видимые товары с локализованными названиями.

    ``lang`` — код языка (ru/en/es); при отсутствии/невалидности
    используется ``WEB_DEFAULT_LANG`` (по умолчанию ``en``).
    """
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        service = CatalogService(session)
        catalog = await service.get_catalog(lang=lang)
        return await service.to_dict(catalog)
