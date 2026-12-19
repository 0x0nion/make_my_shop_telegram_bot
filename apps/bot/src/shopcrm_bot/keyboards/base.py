# keyboards/base.py
"""Базовая инфраструктура сборки клавиатур.

Извлечение локализованных текстов и универсальная сборка Inline-клавиатур
из шаблонов locales/locale.json.
"""
import logging
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from shopcrm_core.locales.utils import SafeDict

logger = logging.getLogger(__name__)


class KeyboardBaseMixin:
    """Базовые методы: извлечение локализованных текстов и универсальная сборка.

    Все статические шаблоны читаются из locales/locale.json,
    динамические клавиатуры собираются из них + данных приложения.
    """

    def __init__(self, locale):
        self.locale = locale

    def get_button_text(
            self,
            path_or_value: Any,
            btn_key: str | list[str] | None = None,
            default: str = "XXX",
            **kwargs
    ) -> str | dict[str, str]:
        """Универсальный извлекатель локализованных текстов.

        Варианты использования:
        1. Один ключ:  get_button_text("admin.orders_menu", "back") -> "⬅️ Назад"
        2. Список:     get_button_text("admin.catalog_navigation", ["back", "save_changes"]) -> dict
        3. Напрямую:   get_button_text({"ru": "Кнопка", "en": "Button"}) -> "Кнопка"
        """
        lang = getattr(self.locale, "lang", "en")

        # 1. Если передали готовое значение кнопки (dict или str-ключ напрямую)
        if btn_key is None:
            if not path_or_value:
                return default

            if isinstance(path_or_value, dict):
                translations = {
                    k: v for k, v in path_or_value.items()
                    if k not in ("callback_data", "url", "symbol") and isinstance(v, str)
                }
                raw_text = (
                        translations.get(lang)
                        or translations.get("en")
                        or next(iter(translations.values()), default)
                )
            else:
                path_str = str(path_or_value)
                if self.locale.has_text(path_str):
                    translated = self.locale.get_text(path_str, **kwargs)
                    raw_text = translated if translated != "XXX" else path_str
                else:
                    raw_text = path_str

            if kwargs and isinstance(raw_text, str):
                try:
                    return raw_text.format_map(SafeDict(kwargs))
                except Exception as e:
                    logger.error(f"[KEYBOARDS] Error formatting text '{raw_text}': {e}")
                    return raw_text

            return str(raw_text)

        # 2. Если передали path в locale.json и ключ(и) кнопок
        kb_data = self.locale.get_keyboard_data(str(path_or_value))
        buttons_dict = kb_data.get("buttons", {}) if isinstance(kb_data, dict) else {}

        # Если btn_key — список ключей -> возвращаем dict {key: text}
        if isinstance(btn_key, list):
            return {
                key: self.get_button_text(buttons_dict.get(key), default=default, **kwargs)
                for key in btn_key
            }

        # Если btn_key — одиночная строка
        btn_val = buttons_dict.get(btn_key)
        if btn_val is not None:
            return self.get_button_text(btn_val, default=default, **kwargs)

        return default

    def get_inline(
            self,
            path: str,
            callbacks: dict[str, str] | None = None,
            exclude: list[str] | None = None,
            **kwargs
    ) -> InlineKeyboardMarkup:
        """Собирает Inline-клавиатуру по пути в locale.json."""
        kb_data = self.locale.get_keyboard_data(path)
        builder = InlineKeyboardBuilder()

        if not isinstance(kb_data, dict):
            logger.error(f"[KEYBOARDS] Structure at path '{path}' must be a dict.")
            return builder.as_markup()

        buttons_dict: dict[str, Any] = kb_data.get("buttons", {})
        sizes: list[int] = kb_data.get("sizes", [])
        callbacks_map = callbacks or {}

        exclude_set = set(exclude or [])
        buttons: list[InlineKeyboardButton] = []
        for btn_key, btn_value in buttons_dict.items():
            if btn_key in exclude_set:
                continue
            if isinstance(btn_value, dict):
                callback_data = btn_value.get("callback_data", btn_key)
                url = btn_value.get("url")
            else:
                callback_data = btn_key
                url = None

            # Вызываем единый get_button_text напрямую
            btn_text = self.get_button_text(btn_value, **kwargs)

            if btn_key in callbacks_map:
                callback_data = callbacks_map[btn_key]

            if kwargs and callback_data:
                try:
                    callback_data = callback_data.format_map(SafeDict(kwargs))
                except Exception as e:
                    logger.error(f"[KEYBOARDS] Error formatting callback '{callback_data}': {e}")

            buttons.append(
                InlineKeyboardButton(text=btn_text, callback_data=callback_data, url=url)
            )

        if buttons:
            if sizes:
                builder.add(*buttons)
                builder.adjust(*sizes)
            else:
                for btn in buttons:
                    builder.row(btn)

        return builder.as_markup()

    def build(
            self,
            path: str,
            callbacks: dict[str, str] | None = None,
            exclude: list[str] | None = None,
            **kwargs
    ) -> InlineKeyboardMarkup:
        """Универсальный alias-метод для быстрой сборки клавиатуры."""
        return self.get_inline(path=path, callbacks=callbacks, exclude=exclude, **kwargs)

    def get_kb(self, key: str, callbacks: dict[str, str] | None = None, **kwargs):
        """Прямая сборка статической клиентской клавиатуры по ключу (legacy-совместимый API).

        Ключи соответствуют разделу keyboards.client в locale.json
        (перенесено из kb.json): get_kb("cancel") -> keyboards.client.cancel.
        """
        return self.build(f"client.{key}", callbacks=callbacks, **kwargs)

    def get_cancel_kb(
            self,
            back_callback: str,
            path: str = "base.action",
            btn_key: str = "cancel"
    ) -> InlineKeyboardMarkup:
        """Универсальная клавиатура отмены/возврата с кастомным callback_data."""
        cancel_text = self.get_button_text(path, btn_key, default="📥 Cancel")

        builder = InlineKeyboardBuilder()
        builder.button(text=cancel_text, callback_data=back_callback)
        return builder.as_markup()

    def get_back_kb(self, back_callback: str) -> InlineKeyboardMarkup:
        """Универсальная клавиатура «⬅️ Назад» с кастомным callback_data."""
        back_text = self.get_button_text("base.back", default="⬅️ Back")

        builder = InlineKeyboardBuilder()
        builder.button(text=back_text, callback_data=back_callback)
        return builder.as_markup()
