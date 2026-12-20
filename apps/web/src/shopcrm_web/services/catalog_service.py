"""Бизнес-логика веб-каталога.

Читает активные категории и видимые товары из БД и собирает локализованные
названия (``LocaleText`` с fallback на язык по умолчанию и на базовые
``Product.name`` / ``Category.name``).
"""

from dataclasses import asdict, dataclass

from shopcrm_core.db.models.locales import LocaleText
from shopcrm_core.db.repositories.shop_repo import ShopRepository
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shopcrm_web.config import ALLOWED_LANGS, config

# Язык fallback для локализованных названий (единый для всех языков).
FALLBACK_LANG = "en"

# entity_type в locale_texts для названий категорий и товаров.
CATEGORY_NAME = "category_name"
PRODUCT_NAME = "product_name"


@dataclass
class CategoryDTO:
    id: int
    name: str
    parent_id: int | None


@dataclass
class ProductDTO:
    id: int
    name: str
    price: float
    unit: str
    category_id: int | None
    image_url: str | None


@dataclass
class CatalogDTO:
    lang: str
    categories: list[CategoryDTO]
    products: list[ProductDTO]


def normalize_lang(lang: str | None) -> str:
    """Валидирует код языка; при отсутствии/невалидности — дефолтный из конфига."""
    if lang in ALLOWED_LANGS:
        return lang
    return config.WEB_DEFAULT_LANG


class CatalogService:
    """Собирает каталог: категории + видимые товары + локализованные названия."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.shop_repo = ShopRepository(session)

    async def get_catalog(self, lang: str | None = None) -> CatalogDTO:
        """Весь видимый каталог: активные категории (все уровни) и видимые товары."""
        lang = normalize_lang(lang)

        categories = await self.shop_repo.get_all_active_categories()
        products = await self.shop_repo.get_all_visible_products()
        names = await self._load_localized_names(lang)

        category_dtos = [
            CategoryDTO(
                id=c.id,
                name=names.get((CATEGORY_NAME, c.id)) or c.name,
                parent_id=c.parent_id,
            )
            for c in categories
        ]
        product_dtos = [
            ProductDTO(
                id=p.id,
                name=names.get((PRODUCT_NAME, p.id)) or p.name,
                price=float(p.price),
                unit=p.unit,
                category_id=p.category_id,
                image_url=f"/photo/{p.id}" if p.image_id else None,
            )
            for p in products
        ]
        return CatalogDTO(lang=lang, categories=category_dtos, products=product_dtos)

    async def to_dict(self, catalog: CatalogDTO) -> dict:
        """Сериализация DTO в JSON-совместимый dict."""
        return {
            "lang": catalog.lang,
            "categories": [asdict(c) for c in catalog.categories],
            "products": [asdict(p) for p in catalog.products],
        }

    async def _load_localized_names(self, lang: str) -> dict[tuple[str, int], str]:
        """Локализованные названия категорий и товаров за 1 запрос.

        Запрашивает целевой язык и fallback; приоритет — целевой язык.
        """
        stmt = select(LocaleText).where(
            LocaleText.entity_type.in_([CATEGORY_NAME, PRODUCT_NAME]),
            LocaleText.language_code.in_([lang, FALLBACK_LANG]),
        )
        locales = (await self.session.execute(stmt)).scalars().all()

        names: dict[tuple[str, int], str] = {}
        for loc in locales:
            if loc.language_code == FALLBACK_LANG:
                names.setdefault((loc.entity_type, loc.entity_id), loc.text)
        for loc in locales:
            if loc.language_code == lang:
                names[(loc.entity_type, loc.entity_id)] = loc.text
        return names
