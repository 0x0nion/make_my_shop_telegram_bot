"""Тесты кнопки «Веб-каталог» в главном меню клиента."""
from shopcrm_bot.config import config as bot_config
from shopcrm_bot.locales import Locale
from shopcrm_bot.services.web_catalog import get_web_catalog_url
from shopcrm_core.db.models.user import User


def _all_buttons(markup):
    return [btn for row in markup.inline_keyboard for btn in row]


def test_main_menu_without_web_url_has_no_url_buttons():
    kb = Locale("en").keyboards.get_main_kb(orders=1, cart=2)
    buttons = _all_buttons(kb)
    # 4 кнопки: Catalog / Cart / Orders / Settings — без URL-кнопок
    assert len(buttons) == 4
    assert all(btn.url is None for btn in buttons)


def test_main_menu_with_web_url_adds_url_button():
    url = "https://shop.example.com/?lang=ru"
    kb = Locale("ru").keyboards.get_main_kb(web_url=url)
    buttons = _all_buttons(kb)

    assert len(buttons) == 5
    web_btn = buttons[-1]
    assert web_btn.url == url
    assert web_btn.callback_data is None
    assert web_btn.text == "🌐 Веб-каталог"


def test_web_catalog_url(monkeypatch):
    monkeypatch.setattr(bot_config, "WEB_APP_URL", "https://shop.example.com/")
    assert get_web_catalog_url(User(language="ru")) == "https://shop.example.com/?lang=ru"
    assert get_web_catalog_url(User(language=None)) == "https://shop.example.com/?lang=en"
    assert get_web_catalog_url(None) == "https://shop.example.com/?lang=en"

    # Кнопка скрывается, если WEB_APP_URL не задан
    monkeypatch.setattr(bot_config, "WEB_APP_URL", "")
    assert get_web_catalog_url(User(language="ru")) is None
