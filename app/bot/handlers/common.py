from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import location_display_name, safe_edit_or_send
from app.bot.keyboards import locations_kb, main_menu_kb, settings_kb
from app.db.models import User
from app.i18n import t

router = Router(name="common")


def _home_text(db_user: User, lang: str) -> str:
    active = db_user.active_player_tag or t("no_active_account", lang)
    loc = location_display_name(db_user.default_location_id, lang)
    return t("home_title", lang, active_account=active, location_name=loc)


@router.message(CommandStart())
@router.message(Command("menu"))
async def cmd_start(message: Message, state: FSMContext, db_user: User, lang: str, is_admin: bool) -> None:
    await state.clear()
    await message.answer(_home_text(db_user, lang), reply_markup=main_menu_kb(lang, is_admin=is_admin))


@router.message(Command("help"))
async def cmd_help(message: Message, lang: str, is_admin: bool) -> None:
    text = (
        "📖 <b>الأوامر المتاحة:</b>\n"
        "• /start أو /menu — القائمة الرئيسية\n"
        "• /lang — تبديل اللغة (العربية / English)\n"
        "• /cancel — إلغاء العملية الحالية\n\n"
        "🤖 <b>أوامر المدير الذكي (AI):</b>\n"
        "• /start_auto — تشغيل التخطيط والمراقبة التلقائية\n"
        "• /stop_auto — إيقاف كامل\n"
        "• /pause | /resume — إيقاف مؤقت / استئناف\n"
        "• /status — عرض حالة المهام (المكتملة والمحظورة)\n"
        "• /priorities — قائمة الأولويات الديناميكية\n"
        "• /daily_report — التقرير اليومي\n\n"
        "يمكنك أيضاً إرسال أوامر طبيعية مثل: <code>ركز على الزراعة وتطوير الدفاعات</code>"
        if lang == "ar"
        else "📖 <b>Available commands:</b>\n"
        "• /start or /menu — Main menu\n"
        "• /lang — Toggle language (Arabic / English)\n"
        "• /cancel — Cancel current input\n\n"
        "🤖 <b>AI Manager commands:</b>\n"
        "• /start_auto — Start automated planning & verification\n"
        "• /stop_auto — Stop completely\n"
        "• /pause | /resume — Pause / resume\n"
        "• /status — Queue summary (verified & blocked)\n"
        "• /priorities — Dynamic priority queue\n"
        "• /daily_report — Daily report\n\n"
        "You can also send natural-language instructions like: <code>Focus on farming and upgrading defenses.</code>"
    )
    await message.answer(text, reply_markup=main_menu_kb(lang, is_admin=is_admin))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, db_user: User, lang: str, is_admin: bool) -> None:
    await state.clear()
    await message.answer(
        t("prompt_cancelled", lang), reply_markup=main_menu_kb(lang, is_admin=is_admin)
    )


@router.message(Command("lang"))
async def cmd_lang(
    message: Message, session: AsyncSession, db_user: User, is_admin: bool
) -> None:
    db_user.language = "en" if db_user.language == "ar" else "ar"
    await session.commit()
    lang = db_user.language
    await message.answer(
        f"{t('lang_switched', lang)}\n\n{_home_text(db_user, lang)}",
        reply_markup=main_menu_kb(lang, is_admin=is_admin),
    )


@router.callback_query(F.data == "home")
async def cb_home(
    call: CallbackQuery, state: FSMContext, db_user: User, lang: str, is_admin: bool
) -> None:
    await state.clear()
    await safe_edit_or_send(
        call, _home_text(db_user, lang), reply_markup=main_menu_kb(lang, is_admin=is_admin)
    )


@router.callback_query(F.data == "settings:lang")
async def cb_toggle_lang(
    call: CallbackQuery, session: AsyncSession, db_user: User, is_admin: bool
) -> None:
    db_user.language = "en" if db_user.language == "ar" else "ar"
    await session.commit()
    lang = db_user.language
    await safe_edit_or_send(
        call,
        f"{t('lang_switched', lang)}\n\n{_home_text(db_user, lang)}",
        reply_markup=main_menu_kb(lang, is_admin=is_admin),
    )


@router.callback_query(F.data == "settings:menu")
async def cb_settings(call: CallbackQuery, db_user: User, lang: str) -> None:
    text = t(
        "settings_title",
        lang,
        lang="العربية" if lang == "ar" else "English",
        location=location_display_name(db_user.default_location_id, lang),
        plan=db_user.plan_code.upper(),
        notif_status=t("notif_on" if db_user.notifications_enabled else "notif_off", lang),
    )
    await safe_edit_or_send(
        call, text, reply_markup=settings_kb(lang, notifications_enabled=db_user.notifications_enabled)
    )


@router.callback_query(F.data == "settings:toggle_notif")
async def cb_toggle_notif(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    db_user.notifications_enabled = not db_user.notifications_enabled
    await session.commit()
    await cb_settings(call, db_user, lang)


@router.callback_query(F.data == "settings:locations")
async def cb_locations(call: CallbackQuery, lang: str) -> None:
    prompt = "🌍 اختر منطقتك الافتراضية:" if lang == "ar" else "🌍 Choose your default region:"
    await safe_edit_or_send(call, prompt, reply_markup=locations_kb(lang))


@router.callback_query(F.data.startswith("loc:set:"))
async def cb_set_location(call: CallbackQuery, session: AsyncSession, db_user: User, lang: str) -> None:
    loc_id = call.data.split(":", 2)[2]
    db_user.default_location_id = loc_id
    await session.commit()
    await cb_settings(call, db_user, lang)
