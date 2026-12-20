# handlers/client/cart/cart.py
import asyncio
import logging
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from shopcrm_core.db.models import User
from shopcrm_core.db.repositories.admin_repo import AdminRepository
from shopcrm_core.db.repositories.shop_repo import ShopRepository
from shopcrm_core.db.repositories.user_repo import UserRepository
from shopcrm_core.services.address_service import build_location_address, normalize_text_address
from shopcrm_core.services.order_service import get_user_order_product_names
from shopcrm_core.services.warehouse_service import WarehouseService

from shopcrm_bot.handlers.client.cart.render_cart import render_cart
from shopcrm_bot.locales import Locale
from shopcrm_bot.services.notification_service import notify_admins_about_new_order
from shopcrm_bot.services.web_catalog import get_web_catalog_url
from shopcrm_bot.states.user_states import UserState
from shopcrm_bot.ui import UIManager

logger = logging.getLogger(__name__)

user_cart_router = Router()


@user_cart_router.callback_query(F.data == "client_cart")
async def shop_main(
    callback: CallbackQuery,
    user_repo: UserRepository,
    state: FSMContext,
):
    await state.set_state(None)
    await state.update_data(cart_message_id=callback.message.message_id)
    await render_cart(event=callback, user_repo=user_repo, state=state)


@user_cart_router.callback_query(F.data == "set_address")
async def get_address(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
):
    locale = Locale(user.language)
    kb = locale.keyboards

    await state.set_state(UserState.waiting_for_address)
    await state.update_data(cart_message_id=callback.message.message_id)

    await UIManager.show(
        event=callback,
        text=locale.get_text("client.user_set_address"),
        reply_markup=kb.get_back_kb("cancel_input"),
    )


@user_cart_router.message(UserState.waiting_for_address)
async def process_address(
    message: Message,
    state: FSMContext,
    user_repo: UserRepository,
    user: User,
):
    locale = Locale(user.language)
    kb = locale.keyboards

    with suppress(TelegramBadRequest):
        await message.delete()

    address = None
    addr_type = None

    if message.location:
        address, addr_type = build_location_address(
            message.location.latitude, message.location.longitude
        )
    elif message.text:
        address, addr_type = normalize_text_address(message.text)

    if address:
        await state.update_data(delivery_address=address, delivery_address_type=addr_type)
        await state.set_state(None)
        await render_cart(event=message, user_repo=user_repo, state=state)
    else:
        data = await state.get_data()
        cart_msg_id = data.get("cart_message_id")
        await UIManager.show(
            event=message,
            text=f"{locale.get_text('client.user_set_address')}\n\n{locale.get_text('client.user_set_address_error')}",
            reply_markup=kb.get_back_kb("cancel_input"),
            message_id_to_edit=cart_msg_id,
        )


@user_cart_router.callback_query(F.data == "set_comment")
async def ask_comment(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
):
    locale = Locale(user.language)
    kb = locale.keyboards

    await state.set_state(UserState.waiting_for_comment)
    await state.update_data(cart_message_id=callback.message.message_id)

    await UIManager.show(
        event=callback,
        text=locale.get_text("client.user_set_comment"),
        reply_markup=kb.get_back_kb("cancel_input"),
    )


@user_cart_router.message(UserState.waiting_for_comment)
async def process_comment(
    message: Message,
    state: FSMContext,
    user_repo: UserRepository,
    user: User,
):
    with suppress(TelegramBadRequest):
        await message.delete()

    if message.text:
        await state.update_data(user_comment=message.text.strip())
        await state.set_state(None)
        await render_cart(event=message, user_repo=user_repo, state=state)


@user_cart_router.callback_query(F.data == "cancel_input")
async def cancel_input(
    callback: CallbackQuery,
    state: FSMContext,
    user_repo: UserRepository,
):
    await state.set_state(None)
    await render_cart(event=callback, user_repo=user_repo, state=state)


@user_cart_router.callback_query(F.data.startswith(("inc_", "dec_")))
async def update_quantity(
    callback: CallbackQuery,
    user_repo: UserRepository,
    shop_repo: ShopRepository,
    state: FSMContext,
):
    try:
        action, product_id_str = callback.data.split("_")
        product_id = int(product_id_str)
    except (ValueError, IndexError):
        logger.warning(f"[CART HANDLER] Invalid quantity callback: {callback.data}")
        await callback.answer()
        return

    change = 1 if action == "inc" else -1

    user, error = await user_repo.update_cart_item(
        user_id=callback.from_user.id,
        product_id=product_id,
        change=change,
    )

    if error and change > 0:
        # Лимит по остатку: показываем алерт с доступным количеством
        product = await shop_repo.get_product_by_id(product_id)
        stock = (product.stock or 0) if product else 0
        key = (
            "client.product_out_of_stock"
            if error == "out_of_stock"
            else "client.product_stock_limit"
        )
        locale = Locale(user.language) if user else Locale("en")
        await callback.answer(text=locale.get_text(key, stock=stock), show_alert=True)
        return

    await render_cart(event=callback, user_repo=user_repo, state=state)


@user_cart_router.callback_query(F.data == "checkout_confirm")
async def checkout_order(
        callback: CallbackQuery,
        bot: Bot,
        user_repo: UserRepository,
        admin_repo: AdminRepository,
        warehouse_service: WarehouseService,
        state: FSMContext,
        user: User,
        admin_ids: list[int],
):
    locale = Locale(user.language)
    kb = locale.keyboards

    user_data = await state.get_data()
    delivery_address = user_data.get("delivery_address")
    delivery_address_type = user_data.get("delivery_address_type")
    user_comment = user_data.get("user_comment")

    order = await user_repo.create_order_from_cart(
        user_id=user.id,
        delivery_address=delivery_address,
        delivery_address_type=delivery_address_type,
        user_comment=user_comment,
    )

    if not order:
        await callback.answer(
            text=locale.get_text("client.user_empty_cart"), show_alert=True
        )
        await render_cart(event=callback, user_repo=user_repo, state=state)
        return

    # Бронируем остаток под заказ: товар остаётся на складе,
    # но становится недоступен для новых заказов (stock - reserved).
    await warehouse_service.apply_order_stock(order, "reserve")

    await state.clear()

    # Уведомляем администраторов о новом заказе в фоне (не блокируем ответ клиенту)
    asyncio.create_task(
        notify_admins_about_new_order(
            bot=bot,
            admin_repo=admin_repo,
            user_repo=user_repo,
            order_id=order.id,
            admin_ids=admin_ids,
        )
    )

    product_names = await get_user_order_product_names(user_repo, order, user.language)
    success_text = locale.format_order(order, product_names=product_names)

    updated_user = await user_repo.get_user_with_cart(user_id=callback.from_user.id)

    orders_count = updated_user.active_orders_count if updated_user else 0
    cart_count = len(updated_user.cart) if updated_user else 0

    await UIManager.show(
        event=callback,
        text=success_text,
        reply_markup=kb.get_main_kb(
            orders=orders_count,
            cart=cart_count,
            web_url=get_web_catalog_url(updated_user),
        ),
    )