# keyboards/admin_orders.py
"""Админские динамические клавиатуры раздела «Заказы»."""
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from shopcrm_core.constants import OrderStatus
from shopcrm_core.services.order_calc import format_discount_marker
from shopcrm_core.utils import format_price


class AdminOrdersKeyboardsMixin:
    """Админские динамические клавиатуры раздела «Заказы»."""

    def get_orders_menu_kb(
            self,
            status_counts: dict[str, int] | None = None,
    ) -> InlineKeyboardMarkup:
        """Меню управления заказами с динамическими счетчиками.

        locale.json использует плейсхолдер {count} в тексте кнопок, поэтому
        значение подставляется индивидуально для каждой кнопки: build() передаёт
        все kwargs каждой кнопке и не может различить счётчики по именам кнопок.
        """
        from shopcrm_core.constants import ADMIN_ORDER_STATUS_FILTERS

        status_map = ADMIN_ORDER_STATUS_FILTERS
        counts = status_counts or {}

        buttons = self.locale.get_keyboard_data("admin.orders_menu")
        btns = buttons.get("buttons", {}) if isinstance(buttons, dict) else {}
        sizes = buttons.get("sizes") if isinstance(buttons, dict) else None

        out_buttons: list[InlineKeyboardButton] = []
        for btn_key, btn_val in btns.items():
            count: int | None = None
            if btn_key == "admin_order_all" and counts:
                count = sum(counts.values())
            elif btn_key in status_map and counts:
                count = counts.get(status_map[btn_key], 0)

            formatted_count = f" ({count})" if count is not None else ""
            text = self.get_button_text(btn_val, default="XXX", count=formatted_count)
            actual_callback = "admin_main_menu" if btn_key == "back" else btn_key
            out_buttons.append(
                InlineKeyboardButton(text=text, callback_data=actual_callback)
            )

        builder = InlineKeyboardBuilder()
        if out_buttons:
            if sizes:
                builder.add(*out_buttons)
                builder.adjust(*sizes)
            else:
                for btn in out_buttons:
                    builder.row(btn)
        return builder.as_markup()

    @staticmethod
    def _format_count(counts: dict, status: str | None) -> str:
        """Символ в скобках только при ненулевом счетчике."""
        count = counts.get(status, 0) if status else counts.get("__all__", 0)
        return f" ({count})" if count > 0 else ""

    def get_orders_list_kb(
            self,
            orders: list,
            current_page: int,
            total_pages: int,
            status: str,
    ) -> InlineKeyboardMarkup:
        """Список заказов админа с круговой пагинацией."""
        builder = InlineKeyboardBuilder()

        button_template = self.get_button_text(
            "text.admin.orders.list_button", default="#{id}"
        )
        back_text = self.get_button_text("base.back", default="⬅️ Back")
        export_text = self.get_button_text(
            "text.admin.orders.export_csv_button", default="📤 Export CSV"
        )

        for order in orders:
            button_text = self.get_button_text(
                button_template,
                id=order.id,
                price=format_price(getattr(order, "total_price", 0) or 0),
                # Маркер скидки (🏷️15%) — наглядно в списке, пусто если нет
                discount_marker=format_discount_marker(
                    getattr(order, "discount_percent", 0)
                ),
                status=self.locale.get_order_status_label(order.status),
                currency=self.locale.get_currency_symbol(),
            )
            builder.row(
                InlineKeyboardButton(
                    text=button_text,
                    # Передаём status и current_page, чтобы «Назад» из карточки
                    # возвращал в тот же список с тем же фильтром и страницей
                    callback_data=f"admin_order_view:{order.id}:{status}:{current_page}",
                )
            )

        # Блок круговой пагинации
        if orders and total_pages > 0:
            prev_page = total_pages if current_page == 1 else current_page - 1
            next_page = 1 if current_page == total_pages else current_page + 1

            builder.row(
                InlineKeyboardButton(
                    text="⬅️",
                    callback_data=f"admin_orders_page:{status}:{prev_page}",
                ),
                InlineKeyboardButton(
                    text=f"{current_page}/{total_pages}",
                    callback_data="noop",
                ),
                InlineKeyboardButton(
                    text="➡️",
                    callback_data=f"admin_orders_page:{status}:{next_page}",
                ),
            )

        # Экспорт текущего отфильтрованного списка в CSV
        builder.row(
            InlineKeyboardButton(
                text=export_text,
                callback_data=f"admin_orders_export:{status}",
            )
        )

        builder.row(
            InlineKeyboardButton(text=back_text, callback_data="admin_orders")
        )

        return builder.as_markup()

    def get_order_detail_kb(
            self,
            order: Any,
            status: str = "all",
            page: int = 1,
    ) -> InlineKeyboardMarkup:
        """Клавиатура карточки заказа (динамическая, зависит от статуса).

        - ``pending``: редактор (принять + правки) + постоянные кнопки, БЕЗ «Запросить оплату».
        - ``processing`` / ``payment_requested`` (не оплачен и клиент ещё не дал ответ —
          нет чека на проверке и способ оплаты не выбран): «Запросить оплату» +
          постоянные кнопки, БЕЗ редактора. Кнопка позволяет админу повторно
          запрашивать оплату, пока клиент не ответил (чек/хэш или наличные).
        - ``delivering`` (не оплачен): «Оплачено» — админ подтверждает получение
          оплаты (например, наличных от клиента курьеру) перед закрытием заказа.
        - остальные статусы: только постоянные кнопки.

        Постоянные кнопки («Написать покупателю», «Изменить статус») — во всех статусах.
        """
        builder = InlineKeyboardBuilder()

        order_status = getattr(order, "status", None)
        is_paid = bool(getattr(order, "is_paid", False))
        proof_type = getattr(order, "payment_proof_type", None)

        texts = self.get_button_text(
            "admin.order_detail",
            [
                "admin_order_accept",
                "admin_order_contact_client",
                "admin_order_edit_items",
                "admin_order_edit_addr",
                "admin_order_edit_shipping",
                "admin_order_edit_comment",
                "admin_order_request_payment",
                "admin_order_mark_paid",
                "admin_order_change_status",
                "back",
            ],
            default="XXX",
        )

        def _row(btn_key: str, callback_key: str) -> None:
            builder.row(
                InlineKeyboardButton(
                    text=texts[btn_key],
                    callback_data=f"{callback_key}:{order.id}:{status}:{page}",
                )
            )

        if order_status == OrderStatus.PENDING.value:
            # Редактор заказа: принять + правки параметров (без «Запросить оплату»)
            _row("admin_order_accept", "admin_order_accept")
            _row("admin_order_edit_items", "admin_order_edit_items")
            _row("admin_order_edit_addr", "admin_order_edit_addr")
            _row("admin_order_edit_shipping", "admin_order_edit_shipping")
            _row("admin_order_edit_comment", "admin_order_edit_comment")
        elif (
                order_status in (
                    OrderStatus.PROCESSING.value,
                    OrderStatus.PAYMENT_REQUESTED.value,
                )
                and not is_paid
                and not proof_type
        ):
            # Заказ ожидает оплаты и клиент ещё не ответил (нет чека на проверке,
            # не выбран наличный расчёт): админ может запросить/повторно запросить оплату
            _row("admin_order_request_payment", "admin_order_request_payment")
        elif order_status == OrderStatus.DELIVERING.value and not is_paid:
            # Заказ в пути и оплата ещё не подтверждена (типично для наличных):
            # админ отмечает получение оплаты перед закрытием заказа
            _row("admin_order_mark_paid", "admin_order_mark_paid")

        # Постоянные кнопки — во всех статусах
        _row("admin_order_contact_client", "admin_order_contact_client")
        _row("admin_order_change_status", "admin_order_change_status")

        builder.row(
            InlineKeyboardButton(
                text=texts["back"],
                callback_data=f"admin_orders_page:{status}:{page}",
            )
        )

        return builder.as_markup()

    def get_order_items_editor_kb(
            self,
            order,
            status: str = "all",
            page: int = 1,
            product_names: dict[int, str] | None = None,
    ) -> InlineKeyboardMarkup:
        """Редактор состава заказа (➖/➕ по позициям, добавить, назад).

        :param product_names: словарь product_id -> локализованное название
            (entity_type='product_name'); при отсутствии — fallback на product.name
        """
        builder = InlineKeyboardBuilder()

        unit_default = self.locale.get_unit(None)

        if order.items:
            for item in order.items:
                if item.product:
                    prod_name = (product_names or {}).get(item.product_id) or item.product.name
                else:
                    prod_name = self.locale.get_text(
                        "admin.orders.deleted_product", product_id=item.product_id
                    )
                unit = (
                    self.locale.get_unit(getattr(item.product, "unit", None))
                    if item.product
                    else unit_default
                )
                builder.row(
                    InlineKeyboardButton(
                        text=f"{prod_name} ({item.quantity} {unit})",
                        callback_data=f"admin_order_noop:{order.id}",
                    ),
                    InlineKeyboardButton(
                        text="➖",
                        callback_data=f"admin_order_dec_item:{order.id}:{item.id}:{status}:{page}",
                    ),
                    InlineKeyboardButton(
                        text="➕",
                        callback_data=f"admin_order_inc_item:{order.id}:{item.id}:{status}:{page}",
                    ),
                )

        add_product_text = self.get_button_text(
            "text.admin.orders.btn_add_product", default="➕ Add product"
        )
        builder.row(
            InlineKeyboardButton(
                text=add_product_text,
                callback_data=f"admin_order_add_item_start:{order.id}:{status}:{page}",
            )
        )

        back_text = self.get_button_text("base.back", default="⬅️ Back")
        builder.row(
            InlineKeyboardButton(
                text=back_text,
                callback_data=f"admin_order_view:{order.id}:{status}:{page}",
            )
        )

        return builder.as_markup()

    def get_order_status_kb(
            self,
            order_id: int,
            status: str = "all",
            page: int = 1,
    ) -> InlineKeyboardMarkup:
        """Выбор нового статуса заказа (все статусы из OrderStatus)."""
        from shopcrm_core.constants import ORDER_STATUS_CODES, ORDER_STATUS_VALUES

        buttons = self.locale.get_keyboard_data("admin.order_status_menu")
        btns = buttons.get("buttons", {}) if isinstance(buttons, dict) else {}
        sizes = buttons.get("sizes") if isinstance(buttons, dict) else None

        # Короткий код фильтра (лимит callback_data — 64 байта); "all" остаётся как есть.
        filter_code = ORDER_STATUS_CODES.get(status, status)

        out_buttons: list[InlineKeyboardButton] = []
        for btn_key, btn_val in btns.items():
            text = self.get_button_text(btn_val, default="XXX")

            if btn_key == "back":
                actual_callback = f"admin_order_view:{order_id}:{status}:{page}"
            elif btn_key in ORDER_STATUS_VALUES:
                actual_callback = (
                    f"admin_order_set_status:{order_id}:{ORDER_STATUS_CODES[btn_key]}:{filter_code}:{page}"
                )
            else:
                continue

            out_buttons.append(
                InlineKeyboardButton(text=text, callback_data=actual_callback)
            )

        builder = InlineKeyboardBuilder()
        if out_buttons:
            if sizes:
                builder.add(*out_buttons)
                builder.adjust(*sizes)
            else:
                for btn in out_buttons:
                    builder.row(btn)
        return builder.as_markup()

    def get_payment_verify_kb(self, order_id: int) -> InlineKeyboardMarkup:
        """Быстрое подтверждение/отклонение оплаты (уведомление админа)."""
        return self.build("admin.payment_verify", order_id=order_id)
