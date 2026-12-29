from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import coc_error_text, safe_edit_or_send
from app.bot.keyboards import cancel_kb, intervals_kb, monitors_menu_kb
from app.bot.states import MonitorStates
from app.core.exceptions import QuotaExceededError
from app.core.security import normalize_tag
from app.db.models import User
from app.db.repositories import (
    add_or_update_monitor,
    delete_monitor,
    list_user_monitors,
    toggle_monitor,
)
from app.i18n import t

router = Router(name="monitoring")


@router.callback_query(F.data == "mon:menu")
async def cb_mon_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    monitors = await list_user_monitors(session, db_user.id)
    text = (
        f"4️⃣ <b>نظام المراقبة والتنبيهات ({len(monitors)})</b>\n\n"
        "راقب اللاعبين والكلانات وحالة الحروب وتقدم الكؤوس بفاصل زمني مخصص."
        if lang == "ar"
        else f"4️⃣ <b>Monitoring & Alerts ({len(monitors)})</b>\n\n"
        "Track players, clans, war states, and trophy progress with custom intervals."
    )
    await safe_edit_or_send(call, text, reply_markup=monitors_menu_kb(monitors, lang))


@router.callback_query(F.data.startswith("mon:add:"))
async def cb_mon_add(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    target_type = call.data.split(":", 2)[2]
    await state.update_data(mon_type=target_type)
    await state.set_state(MonitorStates.waiting_target_tag)
    prompt = t("prompt_clan_tag" if target_type in {"clan", "war"} else "prompt_player_tag", lang)
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="mon:menu"))


@router.message(MonitorStates.waiting_target_tag)
async def msg_mon_tag(message: Message, state: FSMContext, lang: str) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang, back_cb="mon:menu"))
        return
    await state.update_data(mon_tag=tag)
    await state.set_state(MonitorStates.waiting_interval)
    await message.answer(
        "⏱️ اختر الفاصل الزمني للفحص:" if lang == "ar" else "⏱️ Choose check interval:",
        reply_markup=intervals_kb(lang),
    )


@router.callback_query(F.data.startswith("mon:int:"))
async def cb_mon_interval(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    mins = int(call.data.split(":", 2)[2])
    data = await state.get_data()
    mon_type = data.get("mon_type", "player")
    mon_tag = data.get("mon_tag")
    await state.clear()
    if not mon_tag:
        return
    try:
        await add_or_update_monitor(
            session, db_user, target_type=mon_type, target_tag=mon_tag, interval_minutes=mins
        )
    except QuotaExceededError as exc:
        await safe_edit_or_send(call, t("err_quota", lang, limit=str(exc)))
        return
    monitors = await list_user_monitors(session, db_user.id)
    await safe_edit_or_send(call, t("saved", lang), reply_markup=monitors_menu_kb(monitors, lang))


@router.callback_query(F.data.startswith("mon:toggle:"))
async def cb_mon_toggle(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    mid = int(call.data.split(":", 2)[2])
    await toggle_monitor(session, db_user.id, mid)
    monitors = await list_user_monitors(session, db_user.id)
    await safe_edit_or_send(call, t("saved", lang), reply_markup=monitors_menu_kb(monitors, lang))


@router.callback_query(F.data.startswith("mon:del:"))
async def cb_mon_del(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    mid = int(call.data.split(":", 2)[2])
    await delete_monitor(session, db_user.id, mid)
    monitors = await list_user_monitors(session, db_user.id)
    await safe_edit_or_send(call, t("deleted", lang), reply_markup=monitors_menu_kb(monitors, lang))
