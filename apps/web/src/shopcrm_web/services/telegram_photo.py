"""Резолв фото Telegram: file_id -> байты с disk-кэшем.

В БД хранится ``file_id`` Telegram (как в боте). Браузеру file_id не
подходит, поэтому сервер резолвит его через Bot API (``getFile``) и
кэширует скачанный файл на диске. Редирект на ``api.telegram.org``
намеренно не используется: URL файла содержит токен бота.
"""

import hashlib
from pathlib import Path

import httpx
from shopcrm_core.logging import logger

TELEGRAM_API = "https://api.telegram.org"

# Расширение file_path -> Content-Type (поддерживаемые типы фото).
_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class TelegramPhotoService:
    """Скачивает фото по file_id (Bot API) и кэширует на диске."""

    def __init__(self, bot_token: str, media_dir: Path):
        self._bot_token = bot_token
        self._media_dir = Path(media_dir)
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        """Инициализация: каталог кэша + HTTP-клиент."""
        self._media_dir.mkdir(parents=True, exist_ok=True)
        self._client = httpx.AsyncClient(timeout=30.0)

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get_photo(self, file_id: str) -> tuple[bytes, str] | None:
        """Возвращает ``(bytes, content_type)`` или ``None``, если фото недоступно."""
        if not self._client:
            return None

        # 1. Disk-кэш (расширение неизвестно до getFile — перебираем допустимые)
        cached = self._find_cached(file_id)
        if cached is not None:
            return cached.read_bytes(), _CONTENT_TYPES[cached.suffix]

        # 2. Резолв через Bot API и скачивание
        file_path = await self._get_file_path(file_id)
        if not file_path:
            return None

        ext = Path(file_path).suffix.lower()
        content_type = _CONTENT_TYPES.get(ext)
        if not content_type:
            logger.warning(f"[WEB PHOTO] Unsupported photo type: {file_path}")
            return None

        url = f"{TELEGRAM_API}/file/bot{self._bot_token}/{file_path}"
        try:
            resp = await self._client.get(url)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning(f"[WEB PHOTO] Download failed for {file_id[:16]}...: {e}")
            return None

        dest = self._cache_path(file_id, ext)
        try:
            dest.write_bytes(resp.content)
        except OSError as e:
            logger.warning(f"[WEB PHOTO] Cache write failed: {e}")
        return resp.content, content_type

    def _cache_path(self, file_id: str, ext: str) -> Path:
        digest = hashlib.sha1(file_id.encode("utf-8")).hexdigest()[:16]
        return self._media_dir / f"{digest}{ext}"

    def _find_cached(self, file_id: str) -> Path | None:
        digest = hashlib.sha1(file_id.encode("utf-8")).hexdigest()[:16]
        for ext in _CONTENT_TYPES:
            candidate = self._media_dir / f"{digest}{ext}"
            if candidate.exists():
                return candidate
        return None

    async def _get_file_path(self, file_id: str) -> str | None:
        """Bot API getFile: file_id -> file_path (None при ошибке)."""
        try:
            resp = await self._client.post(
                f"{TELEGRAM_API}/bot{self._bot_token}/getFile",
                data={"file_id": file_id},
            )
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            logger.warning(f"[WEB PHOTO] getFile failed for {file_id[:16]}...: {e}")
            return None

        if not payload.get("ok"):
            logger.warning(
                f"[WEB PHOTO] getFile not ok for {file_id[:16]}...: {payload.get('description')}"
            )
            return None
        return payload.get("result", {}).get("file_path")
