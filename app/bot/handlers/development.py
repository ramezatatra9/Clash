from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.formatters import format_goal_line
from app.bot.handlers.helpers import safe_edit_or_send
from app.bot.keyboards import back_home_kb, cancel_kb, dev_menu_kb, plan_kb
from app.bot.states import DevStates
from app.core.exceptions import QuotaExceededError
from app.core.security import esc
from app.db.models import User
from app.db.repositories import (
    add_goal,
    add_plan_item,
    complete_goal,
    delete_goal,
    list_goals,
    list_plan_items,
    toggle_plan_item,
)
from app.i18n import t

router = Router(name="development")


@router.callback_query(F.data == "dev:menu")
async def cb_dev_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    tag = db_user.active_player_tag
    if not tag:
        await safe_edit_or_send(call, t("need_account_first", lang), reply_markup=back_home_kb(lang))
        return
    goals = await list_goals(session, db_user.id, tag)
    lines = [format_goal_line(g) for g in goals[:10]] or [
        "لا توجد أهداف مسجلة بعد. اضغط «إضافة هدف»." if lang == "ar" else "No goals yet. Tap 'Add Goal'."
    ]
    header = (
        f"🛠️ <b>مدير التطوير الذكي — {esc(tag)} [USER]</b>\n"
        "خطط ترقية الأبطال، المباني، الأسوار، الموارد، والخطط اليومية/الأسبوعية:\n\n"
        if lang == "ar"
        else f"🛠️ <b>Smart Development Manager — {esc(tag)} [USER]</b>\n"
        "Track hero, building, wall, and resource goals plus daily/weekly plans:\n\n"
    )
    await safe_edit_or_send(call, header + "\n".join(lines), reply_markup=dev_menu_kb(goals, lang))


@router.callback_query(F.data == "dev:add_goal")
async def cb_add_goal(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(DevStates.waiting_goal_input)
    prompt = (
        "🎯 أرسل الهدف بالصيغة:\n<code>الفئة | العنوان | الأولوية(1-3) | الحالي | الهدف</code>\n"
        "الفئات: <code>hero</code>, <code>building</code>, <code>wall</code>, <code>resource</code>, <code>troop</code>\n"
        "مثال: <code>hero | ترقية الملكة إلى 95 | 1 | 90 | 95</code>"
        if lang == "ar"
        else "🎯 Send goal as:\n<code>category | title | priority(1-3) | current | target</code>\n"
        "Example: <code>hero | Queen to Lv 95 | 1 | 90 | 95</code>"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="dev:menu"))


@router.message(DevStates.waiting_goal_input)
async def msg_add_goal(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = db_user.active_player_tag
    if not tag:
        await state.clear()
        await message.answer(t("need_account_first", lang))
        return
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("⚠️ <code>category | title | priority(1-3) | current | target</code>")
        return
    cat = parts[0][:30]
    title = parts[1][:130]
    try:
        prio = int(parts[2]) if len(parts) >= 3 and parts[2] else 2
        cur = int(parts[3].replace(",", "")) if len(parts) >= 4 and parts[3] else 0
        tgt = int(parts[4].replace(",", "")) if len(parts) >= 5 and parts[4] else 1
    except ValueError:
        await message.answer("⚠️ الأولوية والقيم يجب أن تكون أرقاماً.")
        return
    try:
        await add_goal(
            session, db_user, player_tag=tag, category=cat, title=title,
            priority=prio, current_value=cur, target_value=tgt,
        )
    except QuotaExceededError as exc:
        await state.clear()
        await message.answer(t("err_quota", lang, limit=str(exc)))
        return
    await state.clear()
    goals = await list_goals(session, db_user.id, tag)
    await message.answer(t("saved", lang), reply_markup=dev_menu_kb(goals, lang))


@router.callback_query(F.data.startswith("dev:done:"))
async def cb_complete_goal(call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str) -> None:
    goal_id = int(call.data.split(":", 2)[2])
    await complete_goal(session, db_user.id, goal_id)
    await cb_dev_menu(call, state, session, db_user, lang)


@router.callback_query(F.data.startswith("dev:del:"))
async def cb_delete_goal(call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str) -> None:
    goal_id = int(call.data.split(":", 2)[2])
    await delete_goal(session, db_user.id, goal_id)
    await cb_dev_menu(call, state, session, db_user, lang)


@router.callback_query(F.data.startswith("dev:plan:"))
async def cb_view_plan(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    plan_type = call.data.split(":", 2)[2]
    tag = db_user.active_player_tag
    if not tag:
        await safe_edit_or_send(call, t("need_account_first", lang), reply_markup=back_home_kb(lang))
        return
    items = await list_plan_items(session, db_user.id, tag, plan_type)
    title = (
        ("📅 <b>الخطة اليومية</b>" if plan_type == "daily" else "🗓️ <b>الخطة الأسبوعية</b>")
        if lang == "ar"
        else ("📅 <b>Daily Development Plan</b>" if plan_type == "daily" else "🗓️ <b>Weekly Development Plan</b>")
    )
    await safe_edit_or_send(call, f"{title} — <code>{esc(tag)}</code> [USER]", reply_markup=plan_kb(items, plan_type, lang))


@router.callback_query(F.data.startswith("dev:padd:"))
async def cb_plan_add(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    plan_type = call.data.split(":", 2)[2]
    await state.update_data(plan_type=plan_type)
    await state.set_state(DevStates.waiting_plan_item)
    await safe_edit_or_send(
        call,
        "✍️ أرسل نص المهمة:" if lang == "ar" else "✍️ Send task description:",
        reply_markup=cancel_kb(lang, back_cb=f"dev:plan:{plan_type}"),
    )


@router.message(DevStates.waiting_plan_item)
async def msg_plan_add(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = db_user.active_player_tag
    data = await state.get_data()
    plan_type = data.get("plan_type", "daily")
    if tag and (message.text or "").strip():
        await add_plan_item(
            session, user_id=db_user.id, player_tag=tag, plan_type=plan_type,
            title=(message.text or "").strip()[:150],
        )
    await state.clear()
    items = await list_plan_items(session, db_user.id, tag or "", plan_type)
    await message.answer(t("saved", lang), reply_markup=plan_kb(items, plan_type, lang))


@router.callback_query(F.data.startswith("dev:ptoggle:"))
async def cb_plan_toggle(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    _, _, plan_type, item_id_str = call.data.split(":", 3)
    await toggle_plan_item(session, db_user.id, int(item_id_str))
    items = await list_plan_items(session, db_user.id, db_user.active_player_tag or "", plan_type)
    await safe_edit_or_send(
        call,
        ("📅 <b>تحديث الخطة</b>" if lang == "ar" else "📅 <b>Plan Updated</b>"),
        reply_markup=plan_kb(items, plan_type, lang),
    )
