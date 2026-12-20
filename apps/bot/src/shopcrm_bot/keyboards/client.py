# keyboards/client.py
"""Клиентские динамические клавиатуры (главное меню, каталог, товар, корзина, заказы)."""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from shopcrm_core.services.order_calc import format_discount_marker
from shopcrm_core.utils import format_price


class ClientKeyboardsMixin:
    """Клиентские динамические клавиатуры."""

    def get_main_kb(
        self,
        orders: int = 0,
        cart: int = 0,
        web_url: str | None = None,
    ) -> InlineKeyboardMarkup:
        """Главное меню клиента со счетчиками заказов и корзины.

        Если передан ``web_url`` — добавляет URL-кнопку «Веб-каталог»
        (язык пользователя уже передан в query-параметре ``?lang=``).
        """
        cart_str = f" ({cart})" if cart > 0 else ""
        orders_str = f" ({orders})" if orders > 0 else ""

        markup = self.build(
            "client.user_main_menu",
            callbacks={"client_orders": "client_orders", "client_cart": "client_cart"},
            exclude=["client_web"],
            orders=orders_str,
            cart=cart_str,
        )

        if not web_url:
            return markup

        web_text = self.get_button_text(
            "client.user_main_menu", "client_web", default="🌐 Web catalog"
        )
        builder = InlineKeyboardBuilder()
        for row in markup.inline_keyboard:
            builder.row(*row)
        builder.row(InlineKeyboardButton(text=web_text, url=web_url))
        return builder.as_markup()

    def get_orders_kb(
        self,
        orders: list,
        page: int = 1,
        total_pages: int = 1,
    ) -> InlineKeyboardMarkup:
        """Список всех заказов пользователя с круговой пагинацией."""
        builder = InlineKeyboardBuilder()

        order_template = self.get_button_text(
            "client.orders_list", "order_template", default="Order #{id}"
        )
        back_text = self.get_button_text(
            "client.orders_list", "client_main", default="🔙 Back"
        )

        for order in orders:
            date_str = (
                order.created_at.strftime("%d.%m")
                if getattr(order, "created_at", None) is not None
                else ""
            )
            button_text = self.get_button_text(
                order_template,
                id=order.id,
                date=date_str,
                price=format_price(getattr(order, "total_price", 0) or 0),
                # Маркер скидки (🏷️15%) — наглядно в списке, пусто если нет
                discount_marker=format_discount_marker(
                    getattr(order, "discount_percent", 0)
                ),
                currency=self.locale.get_currency_symbol(),
            )
            builder.row(
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"view_details_order_{order.id}",
                )
            )

        # Блок круговой пагинации (как в админ-списке заказов)
        if orders and total_pages > 1:
            prev_page = total_pages if page == 1 else page - 1
            next_page = 1 if page == total_pages else page + 1

            builder.row(
                InlineKeyboardButton(
                    text="⬅️",
                    callback_data=f"client_orders_page:{prev_page}",
                ),
                InlineKeyboardButton(
                    text=f"{page}/{total_pages}",
                    callback_data="noop",
                ),
                InlineKeyboardButton(
                    text="➡️",
                    callback_data=f"client_orders_page:{next_page}",
                ),
            )

        builder.row(
            InlineKeyboardButton(text=back_text, callback_data="client_main")
        )
        return builder.as_markup()

    def get_client_order_detail_kb(
        self, order_id: int, cancellable: bool, can_reply: bool = True
    ) -> InlineKeyboardMarkup:
        """Клавиатура карточки заказа клиента: условная отмена + написать менеджеру + возврат к списку.

        :param can_reply: показывать ли кнопку «Написать менеджеру»
            (``False`` для отменённых заказов — чат по ним закрыт).
        """
        builder = InlineKeyboardBuilder()

        if cancellable:
            cancel_text = self.get_button_text(
                "client.order_detail", "cancel_order", default="❌ Cancel Order"
            )
            builder.row(
                InlineKeyboardButton(
                    text=cancel_text,
                    callback_data=f"client_order_cancel:{order_id}",
                )
            )

        # Кнопка «Написать менеджеру» — открывает чат переписки по заказу
        # (тот же callback, что и кнопка в сообщении от администратора).
        if can_reply:
            reply_text = self.get_button_text(
                "client.reply_admin", "client_reply_order", default="💬 Write to manager"
            )
            builder.row(
                InlineKeyboardButton(
                    text=reply_text,
                    callback_data=f"client_reply_order:{order_id}",
                )
            )

        back_text = self.get_button_text(
            "client.back_to_orders", "client_orders", default="🔙 Back to list"
        )
        builder.row(
            InlineKeyboardButton(text=back_text, callback_data="client_orders")
        )
        return builder.as_markup()

    def get_shop_keyboard(
            self,
            categories: list,
            products: list,
            current_cat_id: int | None,
            parent_id: int | None,
            category_names: dict[int, str] | None = None,
            product_names: dict[int, str] | None = None,
    ) -> InlineKeyboardMarkup:
        """Иерархическое меню каталога (Категории + Товары + Навигация назад).

        :param product_names: словарь product_id -> локализованное название
            (entity_type='product_name'); при отсутствии — fallback на product.name
        """
        category_names = category_names or {}
        product_names = product_names or {}
        builder = InlineKeyboardBuilder()

        # Категории
        for category in categories:
            cat_text = category_names.get(category.id, getattr(category, "name", ""))
            builder.row(
                InlineKeyboardButton(text=f"{cat_text}", callback_data=f"client_shop_{category.id}")
            )

        # Товары в текущей категории
        for product in products:
            price = getattr(product, "price", 0) or 0
            currency = self.locale.get_currency_symbol(getattr(product, "currency", None))
            btn_text = self.get_button_text(
                "client.shop_navigation",
                "product_button",
                default="{name} — {price} {currency}",
                name=product_names.get(product.id) or product.name,
                price=format_price(price),
                currency=currency,
            )
            builder.row(
                InlineKeyboardButton(text=btn_text, callback_data=f"client_item_{product.id}")
            )

        # Навигация
        nav = self.get_button_text(
            "client.shop_navigation", ["back", "to_main_menu"], default="⬅️ Back"
        )
        if current_cat_id:
            parent_to_go = parent_id if parent_id else "root"
            builder.row(
                InlineKeyboardButton(text=nav["back"], callback_data=f"client_shop_{parent_to_go}")
            )
        else:
            builder.row(
                InlineKeyboardButton(text=nav["to_main_menu"], callback_data="client_main")
            )

        return builder.as_markup()

    def get_product_card_kb(
            self,
            product_id: int,
            category_id: int | None,
            prev_id: int | None,
            next_id: int | None,
            cart_item: int = 0,
            manager_url: str | None = None,
    ) -> InlineKeyboardMarkup:
        """Карточка конкретного товара с пагинацией (⬅️ ➡️), кнопкой корзины и менеджером."""
        texts = self.get_button_text(
            "client.product_card",
            ["add_to_cart", "cart_label", "manager", "back"],
            default="XXX",
        )

        count_str = f" ({cart_item})" if cart_item > 0 else ""
        cart_text = self.get_button_text(
            texts["cart_label"], count=count_str
        )

        back_cat = category_id if category_id else "root"

        builder = InlineKeyboardBuilder()

        # Ряд: Пагинация и добавление
        nav_row = []
        if prev_id:
            nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"prev_{prev_id}"))

        nav_row.append(
            InlineKeyboardButton(
                text=texts["add_to_cart"],
                callback_data=f"order_{product_id}",
                style="success",
            )
        )

        if next_id:
            nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"next_{next_id}"))

        builder.row(*nav_row)

        # Ряд: Перейти в корзину
        builder.row(
            InlineKeyboardButton(text=cart_text, callback_data="client_cart", style="primary")
        )

        # Ряд: Связь с менеджером (только если URL задан в MANAGER_URL)
        if manager_url:
            builder.row(InlineKeyboardButton(text=texts["manager"], url=manager_url))

        # Ряд: Назад к категории
        builder.row(
            InlineKeyboardButton(text=texts["back"], callback_data=f"client_shop_{back_cat}")
        )

        return builder.as_markup()

    def get_cart_kb(
            self,
            cart_items: list,
            product_names: dict[int, str] | None = None,
    ) -> InlineKeyboardMarkup:
        """Меню корзины с изменением количества (➖ / ➕) и оформлением.

        :param product_names: словарь product_id -> локализованное название
            (entity_type='product_name'); при отсутствии — fallback на product.name
        """
        texts = self.get_button_text(
            "client.cart_actions",
            ["set_address", "set_comment", "checkout", "back"],
            default="XXX",
        )
        product_names = product_names or {}

        builder = InlineKeyboardBuilder()

        # Позиции корзины
        for item in cart_items:
            product_name = (
                product_names.get(item.product_id)
                or (item.product.name if getattr(item, "product", None) else "Product")
            )
            builder.row(
                InlineKeyboardButton(text=product_name, callback_data=f"client_item_{item.product_id}"),
                InlineKeyboardButton(text="➖", callback_data=f"dec_{item.product_id}", style="danger"),
                InlineKeyboardButton(text="➕", callback_data=f"inc_{item.product_id}", style="success")
            )

        # Кнопки ввода данных
        builder.row(
            InlineKeyboardButton(text=texts["set_address"], callback_data="set_address"),
            InlineKeyboardButton(text=texts["set_comment"], callback_data="set_comment")
        )

        # Оформление всегда доступно (адрес доставки опционален)
        builder.row(
            InlineKeyboardButton(
                text=texts["checkout"], callback_data="checkout_confirm", style="success"
            )
        )

        builder.row(InlineKeyboardButton(text=texts["back"], callback_data="client_main"))

        return builder.as_markup()

    def get_order_payment_request_kb(self, order_id: int) -> InlineKeyboardMarkup:
        """Выбор способа оплаты для конкретного заказа (для клиента)."""
        return self.build("client.order_payment_request", order_id=order_id)

    def get_language_keyboard(
            self, exclude: list[str] | None = None
    ) -> InlineKeyboardMarkup:
        """Клавиатура выбора языка.

        exclude — ключи кнопок для скрытия (например, ["back"] при первом
        запуске, когда меню, куда возвращаться, ещё нет).
        """
        return self.build("client.language_selection", exclude=exclude)
