# keyboards/admin_shop.py
"""Админские динамические клавиатуры редактора магазина.

Каталог (категории/товары), редактор товара, единицы измерения,
приветствие, реквизиты оплаты.
"""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def build_catalog_edit_kb(
    keyboard_factory,
    categories: list,
    products: list,
    current_cat_id: int | None,
    parent_id: int | None,
    category_names: dict[int, str] | None = None,
    has_description: bool = False,
    product_names: dict[int, str] | None = None,
) -> InlineKeyboardMarkup:
    """Динамический конструктор управления категориями и товарами магазина.

    :param product_names: словарь product_id -> локализованное название
        (entity_type='product_name'); при отсутствии — fallback на product.name
    """
    kb_path = "admin.catalog_navigation"

    # Забираем ВСЕ тексты за один вызов
    txt = keyboard_factory.get_button_text(
        kb_path,
        [
            "back",
            "to_main_menu",
            "delete",
            "add_subcategory",
            "add_product",
            "add_tittle",
            "delete_tittle",
            "save_changes",
        ],
    )

    builder = InlineKeyboardBuilder()
    cat_suffix = f"_{current_cat_id}" if current_cat_id else "_root"

    # 1. Навигация "Назад" / "В главное меню"
    if current_cat_id:
        parent_to_go = parent_id if parent_id else "root"
        builder.row(
            InlineKeyboardButton(
                text=txt["back"], callback_data=f"admin_catalog_{parent_to_go}"
            )
        )
    else:
        builder.row(
            InlineKeyboardButton(
                text=txt["to_main_menu"], callback_data="admin_shop_settings"
            )
        )

    # 2. Список подкатегорий
    for category in categories:
        cat_display_name = (
            category_names.get(category.id)
            if category_names and category.id in category_names
            else category.name
        )
        builder.row(
            InlineKeyboardButton(
                text=f"📁 {cat_display_name}",
                callback_data=f"admin_catalog_{category.id}",
            ),
            InlineKeyboardButton(
                text=txt["delete"],
                callback_data=f"admin_edit_cat:del_cat_{category.id}",
            ),
        )

    # 3. Список товаров
    for product in products:
        prod_display_name = (
            product_names.get(product.id)
            if product_names and product.id in product_names
            else product.name
        )
        builder.row(
            InlineKeyboardButton(
                text=f"📦 {prod_display_name}",
                callback_data=f"admin_item_{product.id}",
            ),
            InlineKeyboardButton(
                text=txt["delete"],
                callback_data=f"admin_edit_cat:del_item_{product.id}",
            ),
        )

    # 4. Управление и добавление
    builder.row(
        InlineKeyboardButton(
            text=txt["add_subcategory"],
            callback_data=f"admin_edit_cat:add_cat{cat_suffix}",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=txt["add_product"],
            callback_data=f"admin_edit_cat:add_item{cat_suffix}",
        )
    )

    # 5. Кнопки описания
    title_row = [
        InlineKeyboardButton(
            text=txt["add_tittle"],
            callback_data=f"admin_edit_cat:add_tittle{cat_suffix}",
        )
    ]
    if has_description:
        title_row.append(
            InlineKeyboardButton(
                text=txt["delete_tittle"],
                callback_data=f"admin_edit_cat:del_tittle{cat_suffix}",
            )
        )
    builder.row(*title_row)

    # 6. Сохранение
    builder.row(
        InlineKeyboardButton(
            text=txt["save_changes"], callback_data="admin_edit_cat:save_shop"
        )
    )
    return builder.as_markup()


class AdminShopKeyboardsMixin:
    """Админские динамические клавиатуры редактора магазина."""

    def build_catalog_edit_kb(
            self,
            categories: list,
            products: list,
            current_cat_id: int | None,
            parent_id: int | None,
            category_names: dict[int, str] | None = None,
            has_description: bool = False,
            product_names: dict[int, str] | None = None,
    ) -> InlineKeyboardMarkup:
        """Динамический конструктор управления категориями и товарами магазина."""
        return build_catalog_edit_kb(
            keyboard_factory=self,
            categories=categories,
            products=products,
            current_cat_id=current_cat_id,
            parent_id=parent_id,
            category_names=category_names,
            has_description=has_description,
            product_names=product_names,
        )

    def get_unit_selection_kb(self, product_id: int | None = None) -> InlineKeyboardMarkup:
        """Клавиатура выбора единицы измерения (единицы из locale.json)."""
        builder = InlineKeyboardBuilder()

        units_data = self.locale.locales.get("units", {})
        lang = self.locale.lang

        for unit_code, labels in units_data.items():
            if unit_code == "default" or not isinstance(labels, dict):
                continue
            label_text = labels.get(lang) or labels.get("en") or labels.get("ru") or unit_code

            if product_id is not None:
                callback_data = f"admin_set_unit_{product_id}_{unit_code}"
            else:
                callback_data = f"admin_select_unit_{unit_code}"

            builder.button(text=f"📦 {label_text}", callback_data=callback_data)

        builder.adjust(3)

        back_text = self.get_button_text("base.back", default="⬅️ Back")
        back_callback = (
            f"admin_item_{product_id}" if product_id is not None else "admin_cancel_action"
        )
        builder.row(InlineKeyboardButton(text=back_text, callback_data=back_callback))

        return builder.as_markup()

    def get_payment_details_editor_kb(self, has_text: bool) -> InlineKeyboardMarkup:
        """Редактор платежных данных: Изменить / Добавить + Назад."""
        edit_btn_key = "edit" if has_text else "add"
        texts = self.get_button_text(
            "admin.payment_editor", [edit_btn_key, "back"], default="XXX"
        )

        builder = InlineKeyboardBuilder()
        builder.button(
            text=texts[edit_btn_key],
            callback_data="admin_edit_payment_text",
        )
        builder.button(
            text=texts["back"],
            callback_data="admin_shop_settings",
        )
        builder.adjust(1)
        return builder.as_markup()

    def get_welcome_editor_kb(self, has_photo: bool = False) -> InlineKeyboardMarkup:
        """Редактор приветственного сообщения и фото."""
        buttons = self.locale.get_keyboard_data("admin.welcome_editor")
        btns = buttons.get("buttons", {}) if isinstance(buttons, dict) else {}

        texts = {
            key: self.get_button_text(btns.get(key), default="XXX")
            for key in (
                "admin_edit_wel_text",
                "admin_edit_wel_photo",
                "admin_edit_wel_del_photo",
                "admin_shop_settings",
            )
        }

        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text=texts["admin_edit_wel_text"], callback_data="admin_edit_wel_text")
        )
        builder.row(
            InlineKeyboardButton(text=texts["admin_edit_wel_photo"], callback_data="admin_edit_wel_photo")
        )
        if has_photo:
            builder.row(
                InlineKeyboardButton(text=texts["admin_edit_wel_del_photo"], callback_data="admin_edit_wel_del_photo")
            )
        builder.row(
            InlineKeyboardButton(text=texts["admin_shop_settings"], callback_data="admin_shop_settings")
        )
        return builder.as_markup()

    def get_product_editor_kb(
            self,
            product_id: int,
            category_id: int | str,
            has_photo: bool = False,
    ) -> InlineKeyboardMarkup:
        """Управление характеристиками конкретного товара.

        Кнопки фото зависят от наличия фото у товара:
        - без фото: «📸 Добавить фото»;
        - с фото: «📸 Изменить фото» + «🗑 Удалить фото».
        """
        exclude = ["edit_photo"] if has_photo else ["edit_photo_change", "delete_photo"]
        return self.build(
            "admin.product_editor",
            callbacks={
                "back": f"admin_catalog_{category_id}",
            },
            id=product_id,
            exclude=exclude,
        )
