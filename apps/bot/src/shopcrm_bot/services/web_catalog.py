"""Веб-каталог: сборка ссылки с языком пользователя."""

from shopcrm_core.db.models.user import User

from shopcrm_bot.config import config


def get_web_catalog_url(user: User | None) -> str | None:
    """URL веб-каталога с языком пользователя (``?lang=``).

    Возвращает ``None``, если ``WEB_APP_URL`` не задан — в этом случае
    кнопка «Веб-каталог» в главном меню скрывается.
    """
    if not config.WEB_APP_URL:
        return None
    lang = user.language if user and user.language else "en"
    return f"{config.WEB_APP_URL.rstrip('/')}/?lang={lang}"
