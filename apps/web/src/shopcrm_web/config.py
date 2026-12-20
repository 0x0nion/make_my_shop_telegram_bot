"""Конфигурация веб-приложения SHOPCRM (self-hosted).

Наследует базовый конфиг core (``DATABASE_URL``, ``LOG_LEVEL``, ``DEBUG``,
``LOGS_DIR``) и добавляет веб-специфичные настройки (``BOT_TOKEN``,
``WEB_HOST``, ``WEB_PORT``, ``WEB_MEDIA_DIR``, ``WEB_DEFAULT_LANG``).
"""

from pydantic import SecretStr, field_validator
from shopcrm_core.config import Settings as CoreSettings

# Языки каталога (синхронизировано с локалями core).
ALLOWED_LANGS = ("ru", "en", "es")


class WebSettings(CoreSettings):
    """Конфиг веб-приложения: core-настройки + Telegram (фото) + сервер."""

    # Токен бота: нужен для резолва фото товаров (file_id -> байты).
    BOT_TOKEN: SecretStr
    # Адрес и порт запуска uvicorn.
    WEB_HOST: str = "0.0.0.0"
    WEB_PORT: int = 8000
    # Каталог disk-кэша скачанных из Telegram фото.
    WEB_MEDIA_DIR: str = "media_cache"
    # Язык каталога по умолчанию, если параметр ?lang= отсутствует/невалиден.
    WEB_DEFAULT_LANG: str = "en"

    @field_validator("WEB_DEFAULT_LANG")
    @classmethod
    def _validate_default_lang(cls, v: str) -> str:
        if v not in ALLOWED_LANGS:
            raise ValueError(f"WEB_DEFAULT_LANG must be one of {list(ALLOWED_LANGS)}")
        return v


config = WebSettings()
