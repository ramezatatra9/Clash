from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import safe_edit_or_send
from app.bot.keyboards import back_home_kb, cancel_kb, store_kb
from app.bot.states import StoreStates
from app.core.security import esc
from app.db.models import User
from app.db.repositories import create_service_order, ensure_default_services, list_services

router = Router(name="store")


@router.callback_query(F.data == "store:menu")
async def cb_store_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    await state.clear()
    await ensure_default_services(session)
    items = await list_services(session, active_only=True)
    lines = []
    for it in items:
        title = it.title_ar if lang == "ar" else it.title_en
        desc = it.description_ar if lang == "ar" else it.description_en
        lines.append(f"• <b>{esc(title)}</b> — <b>{it.price:.2f} {esc(it.currency)}</b>\n  {esc(desc)}")
    header = (
        "1️⃣8️⃣ <b>متجر الخدمات والباقات</b>\n\n"
        if lang == "ar"
        else "1️⃣8️⃣ <b>Services & Plans Store</b>\n\n"
    )
    footer = (
        "\n\n<i>اضغط على الخدمة لتسجيل طلب وتواصل الإدارة معك.</i>"
        if lang == "ar"
        else "\n\n<i>Select a service to submit a request for admin follow-up.</i>"
    )
    await safe_edit_or_send(call, header + "\n\n".join(lines) + footer, reply_markup=store_kb(items, lang))


@router.callback_query(F.data.startswith("store:buy:"))
async def cb_store_buy(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    sid = int(call.data.split(":", 2)[2])
    await state.update_data(service_id=sid)
    await state.set_state(StoreStates.waiting_order_note)
    prompt = (
        "📝 أرسل ملاحظة قصيرة أو طريقة التواصل المطلوبة لإتمام الطلب:"
        if lang == "ar"
        else "📝 Send a short note or preferred contact detail to submit your request:"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="store:menu"))


@router.message(StoreStates.waiting_order_note)
async def msg_store_note(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    data = await state.get_data()
    sid = data.get("service_id")
    await state.clear()
    if sid:
        order = await create_service_order(
            session,
            user_id=db_user.id,
            service_id=int(sid),
            player_tag=db_user.active_player_tag,
            notes=(message.text or "").strip()[:400],
        )
        msg = (
            f"✅ تم تسجيل طلبك بنجاح (رقم <code>#{order.id}</code>). ستقوم الإدارة بمراجعته قريباً."
            if lang == "ar"
            else f"✅ Order submitted (ID <code>#{order.id}</code>). Our team will review it shortly."
        )
    else:
        msg = "⚠️ حدث خطأ."
    await message.answer(msg, reply_markup=back_home_kb(lang, back_cb="store:menu"))
