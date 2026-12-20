# handlers/client/order/order.py
import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from shopcrm_core.constants import OrderStatus
from shopcrm_core.db.models import User
from shopcrm_core.db.repositories.admin_repo import AdminRepository
from shopcrm_core.db.repositories.user_repo import UserRepository
from shopcrm_core.services.order_service import get_user_order_product_names
from shopcrm_core.services.warehouse_service import WarehouseService

from shopcrm_bot.handlers.client.order_reply import ClientReplyStates
from shopcrm_bot.locales import Locale
from shopcrm_bot.services.notification_service import notify_admins_about_cancellation
from shopcrm_bot.services.web_catalog import get_web_catalog_url
from shopcrm_bot.ui import UIManager

logger = logging.getLogger(__name__)
user_order_router = Router()

# Количество заказов на одной странице списка
ORDERS_PER_PAGE = 10


async def _clear_reply_state(state: FSMContext) -> None:
    """Сбрасывает FSM-состояние ввода ответа, если пользователь ушёл из чата по навигации.

    Без этого следующий текст клиента был бы ошибочно принят за ответ
    по заказу (кнопки «Назад к списку» / «Посмотреть заказ» доступны
    и во время ожидания ответа).
    """
    if await state.get_state() == ClientReplyStates.waiting_for_reply.state:
        await state.clear()


async def _show_orders_page(
    callback: CallbackQuery,
    user_repo: UserRepository,
    user: User,
    page: int,
):
    """Показывает страницу списка всех заказов пользователя."""
    locale = Locale(user.language)
    kb_manager = locale.keyboards

    orders, total = await user_repo.get_user_orders(
        user_id=user.id, page=page, per_page=ORDERS_PER_PAGE
    )
    total_pages = max(1, (total + ORDERS_PER_PAGE - 1) // ORDERS_PER_PAGE)
    page = max(1, min(page, total_pages))

    if not orders:
        text = locale.get_text("client.user_empty_orders")
        reply_markup = kb_manager.get_main_kb(
            orders=user.active_orders_count,
            cart=len(getattr(user, "cart", []) or []),
            web_url=get_web_catalog_url(user),
        )
    else:
        text = locale.get_text("client.user_orders_title")
        reply_markup = kb_manager.get_orders_kb(
            orders, page=page, total_pages=total_pages
        )

    await UIManager.show(
        event=callback,
        text=text,
        reply_markup=reply_markup,
    )


@user_order_router.callback_query(F.data == "client_orders")
async def show_orders(
    callback: CallbackQuery,
    state: FSMContext,
    user_repo: UserRepository,
    user: User,
):
    """Отображает список всех заказов пользователя (первая страница)."""
    await _clear_reply_state(state)
    await _show_orders_page(callback, user_repo, user, page=1)


@user_order_router.callback_query(F.data.startswith("client_orders_page:"))
async def show_orders_page(
    callback: CallbackQuery,
    state: FSMContext,
    user_repo: UserRepository,
    user: User,
):
    """Пагинация списка заказов пользователя."""
    try:
        page = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        logger.warning(f"[ORDER HANDLER] Invalid page callback: {callback.data}")
        await callback.answer()
        return
    await _clear_reply_state(state)
    await _show_orders_page(callback, user_repo, user, page=page)


@user_order_router.callback_query(F.data.startswith("view_details_order_"))
async def view_order_details(
    callback: CallbackQuery,
    state: FSMContext,
    user_repo: UserRepository,
    user: User,
):
    """Отображает подробную информацию по конкретному заказу."""
    locale = Locale(user.language)
    kb_manager = locale.keyboards
    await _clear_reply_state(state)

    try:
        order_id = int(callback.data.split("_")[-1])
    except (IndexError, ValueError):
        logger.warning(f"[ORDER HANDLER] Invalid order callback: {callback.data}")
        await callback.answer()
        return

    order = await user_repo.get_order_with_items(order_id, user.id)

    if not order:
        await callback.answer(
            text=locale.get_text("client.user_order_not_found"),
            show_alert=True,
        )
        return

    product_names = await get_user_order_product_names(user_repo, order, user.language)
    text = locale.format_order(
        order,
        template_key="client.user_order_details",
        product_names=product_names,
    )
    reply_markup = kb_manager.get_client_order_detail_kb(
        order_id=order.id,
        cancellable=OrderStatus.is_cancellable_by_client(order.status),
        can_reply=order.status != OrderStatus.CANCELLED.value,
    )

    await UIManager.show(
        event=callback,
        text=text,
        reply_markup=reply_markup,
    )


@user_order_router.callback_query(F.data.startswith("client_order_cancel:"))
async def confirm_cancel_order(
    callback: CallbackQuery,
    user_repo: UserRepository,
    user: User,
):
    """Показывает подтверждение отмены заказа (только для отменяемых статусов)."""
    locale = Locale(user.language)

    try:
        order_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        logger.warning(f"[ORDER HANDLER] Invalid cancel callback: {callback.data}")
        await callback.answer()
        return

    order = await user_repo.get_order_with_items(order_id, user.id)
    if not order:
        await callback.answer(
            text=locale.get_text("client.user_order_not_found"),
            show_alert=True,
        )
        return

    if not OrderStatus.is_cancellable_by_client(order.status):
        await callback.answer(
            text=locale.get_text("client.order_cancel_denied"),
            show_alert=True,
        )
        return

    confirm_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=locale.get_text("client.cancel_order_confirm_yes"),
            callback_data=f"client_order_cancel_confirm:{order_id}",
        ),
        InlineKeyboardButton(
            text=locale.get_text("client.cancel_order_confirm_no"),
            callback_data=f"view_details_order_{order_id}",
        ),
    ]])

    await UIManager.show(
        event=callback,
        text=locale.get_text("client.cancel_order_confirm_prompt", order_id=order_id),
        reply_markup=confirm_kb,
    )


@user_order_router.callback_query(F.data.startswith("client_order_cancel_confirm:"))
async def do_cancel_order(
    callback: CallbackQuery,
    user_repo: UserRepository,
    admin_repo: AdminRepository,
    warehouse_service: WarehouseService,
    user: User,
    bot: Bot,
    admin_ids: list[int],
):
    """Отменяет заказ, уведомляет администраторов и перерисовывает карточку."""
    locale = Locale(user.language)

    try:
        order_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        logger.warning(f"[ORDER HANDLER] Invalid cancel confirm callback: {callback.data}")
        await callback.answer()
        return

    order = await user_repo.cancel_order(order_id, user.id)
    if not order:
        await callback.answer(
            text=locale.get_text("client.order_cancel_denied"),
            show_alert=True,
        )
        return

    # Возвращаем бронирование (release): товар снова доступен для новых заказов.
    # Загружаем заказ с позициями (в cancel_order они не подгружаются).
    order_with_items = await admin_repo.get_order_by_id(order_id)
    if order_with_items:
        await warehouse_service.apply_order_stock(order_with_items, "release")

    await callback.answer(
        text=locale.get_text("client.order_cancelled", order_id=order_id),
        show_alert=True,
    )

    # Уведомляем администраторов в фоне (не блокируем ответ клиенту)
    asyncio.create_task(
        notify_admins_about_cancellation(
            bot=bot, user_repo=user_repo, order_id=order_id, admin_ids=admin_ids
        )
    )

    # Перерисовываем карточку заказа (кнопки отмены и чата уже не показываются)
    product_names = await get_user_order_product_names(user_repo, order, user.language)
    text = locale.format_order(order, template_key="client.user_order_details", product_names=product_names)
    reply_markup = locale.keyboards.get_client_order_detail_kb(
        order_id=order.id,
        cancellable=False,
        can_reply=False,
    )
    await UIManager.show(
        event=callback,
        text=text,
        reply_markup=reply_markup,
    )