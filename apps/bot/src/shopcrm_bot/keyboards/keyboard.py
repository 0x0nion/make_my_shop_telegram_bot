# keyboards/keyboard.py
from shopcrm_bot.keyboards.admin_orders import AdminOrdersKeyboardsMixin
from shopcrm_bot.keyboards.admin_shop import AdminShopKeyboardsMixin
from shopcrm_bot.keyboards.admin_users import AdminUsersKeyboardsMixin
from shopcrm_bot.keyboards.base import KeyboardBaseMixin
from shopcrm_bot.keyboards.client import ClientKeyboardsMixin


class KeyboardFactory(
    KeyboardBaseMixin,
    ClientKeyboardsMixin,
    AdminOrdersKeyboardsMixin,
    AdminUsersKeyboardsMixin,
    AdminShopKeyboardsMixin,
):
    """Единый генератор Inline-клавиатур для системы «1 сообщение».

    Все статические шаблоны читаются из locales/locale.json,
    динамические клавиатуры собираются из них + данных приложения.

    Реализация разбита на миксины по доменам:
    - ``KeyboardBaseMixin`` (base.py) — локализованные тексты и универсальная сборка;
    - ``ClientKeyboardsMixin`` (client.py) — клиентские экраны;
    - ``AdminOrdersKeyboardsMixin`` (admin_orders.py) — раздел «Заказы»;
    - ``AdminUsersKeyboardsMixin`` (admin_users.py) — разделы «Юзеры» и «Работники»;
    - ``AdminShopKeyboardsMixin`` (admin_shop.py) — редактор магазина.
    """
