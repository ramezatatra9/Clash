from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import safe_edit_or_send
from app.bot.keyboards import admin_menu_kb, back_home_kb, cancel_kb
from app.bot.states import AdminStates
from app.core.security import esc
from app.db.models import ApiUsageLog, ErrorLog, ServiceCatalogItem, User
from app.db.repositories import (
    assign_subscription,
    get_admin_overview_stats,
    list_services,
    record_broadcast_log,
)
from app.i18n import t

router = Router(name="admin")


@router.callback_query(F.data == "admin:menu")
async def cb_admin_menu(call: CallbackQuery, state: FSMContext, is_admin: bool, lang: str) -> None:
    if not is_admin:
        await call.answer(t("unauthorized", lang), show_alert=True)
        return
    await state.clear()
    text = (
        "👑 <b>لوحة تحكم الإدارة</b>\nاختر القسم المطلوب:"
        if lang == "ar"
        else "👑 <b>Administration Panel</b>\nChoose a management module:"
    )
    await safe_edit_or_send(call, text, reply_markup=admin_menu_kb(lang))


@router.callback_query(F.data == "admin:stats")
async def cb_admin_stats(call: CallbackQuery, session: AsyncSession, is_admin: bool, lang: str) -> None:
    if not is_admin:
        await call.answer(t("unauthorized", lang), show_alert=True)
        return
    s = await get_admin_overview_stats(session)
    text = (
        f"📊 <b>إحصائيات البوت</b>\n"
        f"👥 المستخدمون: {s['users_total']} (نشط 24س: {s['users_active_24h']})\n"
        f"🎮 الحسابات المسجلة: {s['accounts_total']}\n"
        f"🔔 المراقبات النشطة: {s['monitors_active']}\n"
        f"📇 الفهرس المحلي: {s['indexed_players']}\n"
        f"🛒 طلبات معلقة: {s['orders_pending']}\n"
        f"📡 طلبات API (24س): {s['api_24h']} (Cache Hit: {s['api_cache_hit_rate']}%)\n"
        f"🧾 الأخطاء (24س): {s['errors_24h']}"
    )
    await safe_edit_or_send(call, text, reply_markup=back_home_kb(lang, back_cb="admin:menu"))


@router.callback_query(F.data == "admin:api")
async def cb_admin_api(call: CallbackQuery, session: AsyncSession, is_admin: bool, lang: str) -> None:
    if not is_admin:
        await call.answer(t("unauthorized", lang), show_alert=True)
        return
    day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    res = await session.execute(
        select(
            ApiUsageLog.endpoint_group,
            func.count(ApiUsageLog.id),
            func.avg(ApiUsageLog.latency_ms),
        )
        .where(ApiUsageLog.created_at >= day_ago)
        .group_by(ApiUsageLog.endpoint_group)
        .order_by(desc(func.count(ApiUsageLog.id)))
        .limit(12)
    )
    rows = res.all()
    lines = [f"• <code>{grp}</code>: {cnt} reqs (avg {int(avg or 0)}ms)" for grp, cnt, avg in rows] or ["• —"]
    await safe_edit_or_send(
        call,
        "📡 <b>استخدام Clash API (آخر 24 ساعة)</b>\n\n" + "\n".join(lines),
        reply_markup=back_home_kb(lang, back_cb="admin:menu"),
    )


@router.callback_query(F.data == "admin:errors")
async def cb_admin_errors(call: CallbackQuery, session: AsyncSession, is_admin: bool, lang: str) -> None:
    if not is_admin:
        await call.answer(t("unauthorized", lang), show_alert=True)
        return
    res = await session.execute(select(ErrorLog).order_by(desc(ErrorLog.created_at)).limit(10))
    logs = res.scalars().all()
    lines = [
        f"• <code>{l.created_at.strftime('%m-%d %H:%M')}</code> [{esc(l.error_type)}] {esc(l.message[:80])}"
        for l in logs
    ] or ["• لا توجد أخطاء مسجلة."]
    await safe_edit_or_send(
        call, "🧾 <b>آخر الأخطاء</b>\n\n" + "\n".join(lines), reply_markup=back_home_kb(lang, back_cb="admin:menu")
    )


@router.callback_query(F.data == "admin:users")
async def cb_admin_users(call: CallbackQuery, session: AsyncSession, is_admin: bool, lang: str) -> None:
    if not is_admin:
        await call.answer(t("unauthorized", lang), show_alert=True)
        return
    res = await session.execute(select(User).order_by(desc(User.last_seen_at)).limit(15))
    users = res.scalars().all()
    lines = [
        f"• <code>{u.telegram_id}</code> @{esc(u.username or '-')} | {u.plan_code} | {'🚫' if u.is_banned else '✅'}"
        for u in users
    ]
    await safe_edit_or_send(
        call, "👥 <b>أحدث المستخدمين</b>\n\n" + "\n".join(lines), reply_markup=back_home_kb(lang, back_cb="admin:menu")
    )


@router.callback_query(F.data == "admin:ban")
async def cb_admin_ban(call: CallbackQuery, state: FSMContext, is_admin: bool, lang: str) -> None:
    if not is_admin:
        return
    await state.set_state(AdminStates.waiting_ban_user_id)
    await safe_edit_or_send(
        call, "🚫 أرسل Telegram ID لتبديل حالة الحظر:", reply_markup=cancel_kb(lang, back_cb="admin:menu")
    )


@router.message(AdminStates.waiting_ban_user_id)
async def msg_admin_ban(
    message: Message, state: FSMContext, session: AsyncSession, is_admin: bool, lang: str
) -> None:
    if not is_admin:
        return
    await state.clear()
    try:
        tid = int((message.text or "").strip())
    except ValueError:
        await message.answer("⚠️ ID غير صالح.")
        return
    u = await session.scalar(select(User).where(User.telegram_id == tid))
    if not u:
        await message.answer("🔍 المستخدم غير موجود.")
        return
    u.is_banned = not u.is_banned
    await session.commit()
    await message.answer(
        f"✅ <code>{tid}</code> → {'محظور' if u.is_banned else 'مفعل'}",
        reply_markup=admin_menu_kb(lang),
    )


@router.callback_query(F.data == "admin:subs")
async def cb_admin_subs(call: CallbackQuery, state: FSMContext, is_admin: bool, lang: str) -> None:
    if not is_admin:
        return
    await state.set_state(AdminStates.waiting_sub_input)
    await safe_edit_or_send(
        call,
        "💳 أرسل بالصيغة: <code>telegram_id | plan_code | days</code>\n"
        "الباقات: <code>free</code>, <code>pro</code>, <code>clan_leader</code>, <code>vip</code>",
        reply_markup=cancel_kb(lang, back_cb="admin:menu"),
    )


@router.message(AdminStates.waiting_sub_input)
async def msg_admin_subs(
    message: Message, state: FSMContext, session: AsyncSession, is_admin: bool, lang: str
) -> None:
    if not is_admin:
        return
    await state.clear()
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("⚠️ الصيغة غير صحيحة.")
        return
    try:
        tid = int(parts[0])
        plan = parts[1].lower()
        days = int(parts[2]) if len(parts) >= 3 else 30
    except ValueError:
        await message.answer("⚠️ قيم غير صالحة.")
        return
    user = await assign_subscription(session, tid, plan, days)
    if not user:
        await message.answer("🔍 المستخدم غير موجود.")
        return
    await message.answer(f"✅ تم تحديث باقة <code>{tid}</code> إلى <b>{plan}</b> ({days} يوم).", reply_markup=admin_menu_kb(lang))


@router.callback_query(F.data == "admin:services")
async def cb_admin_services(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, is_admin: bool, lang: str
) -> None:
    if not is_admin:
        return
    items = await list_services(session, active_only=False)
    lines = [f"• <code>{it.code}</code>: {esc(it.title_ar)} ({it.price:.2f} {it.currency})" for it in items]
    await state.set_state(AdminStates.waiting_service_input)
    text = (
        "🛍️ <b>إدارة الخدمات</b>\n" + ("\n".join(lines) or "—") + "\n\n"
        "لإضافة خدمة أرسل:\n<code>code | عنوان عربي | English Title | السعر | USD</code>"
    )
    await safe_edit_or_send(call, text, reply_markup=cancel_kb(lang, back_cb="admin:menu"))


@router.message(AdminStates.waiting_service_input)
async def msg_admin_service(
    message: Message, state: FSMContext, session: AsyncSession, is_admin: bool, lang: str
) -> None:
    if not is_admin:
        return
    await state.clear()
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 4:
        await message.answer("⚠️ الصيغة غير مكتملة.")
        return
    try:
        price = float(parts[3])
    except ValueError:
        await message.answer("⚠️ السعر غير صالح.")
        return
    currency = parts[4] if len(parts) >= 5 else "USD"
    session.add(
        ServiceCatalogItem(
            code=parts[0][:40], title_ar=parts[1][:110], title_en=parts[2][:110],
            price=price, currency=currency[:10],
        )
    )
    await session.commit()
    await message.answer(t("saved", lang), reply_markup=admin_menu_kb(lang))


@router.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(call: CallbackQuery, state: FSMContext, is_admin: bool, lang: str) -> None:
    if not is_admin:
        return
    await state.set_state(AdminStates.waiting_broadcast_text)
    await safe_edit_or_send(
        call, "📢 أرسل نص الرسالة الجماعية (HTML مدعوم):", reply_markup=cancel_kb(lang, back_cb="admin:menu")
    )


@router.message(AdminStates.waiting_broadcast_text)
async def msg_admin_broadcast(
    message: Message, state: FSMContext, session: AsyncSession, bot: Bot, is_admin: bool, lang: str
) -> None:
    if not is_admin:
        return
    text = (message.text or "").strip()
    await state.clear()
    if not text:
        return
    res = await session.execute(select(User.telegram_id).where(User.is_banned.is_(False)))
    recipients = [r for r in res.scalars().all()]
    ok = fail = 0
    for tid in recipients:
        try:
            await bot.send_message(tid, text)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.04)
    await record_broadcast_log(
        session,
        admin_telegram_id=message.from_user.id if message.from_user else 0,
        message_preview=text,
        total_recipients=len(recipients),
        succeeded=ok,
        failed=fail,
    )
    await message.answer(
        f"📢 تم الإرسال: ✅ {ok} | ❌ {fail} (من {len(recipients)})",
        reply_markup=admin_menu_kb(lang),
    )
