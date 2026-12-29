from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import fetch_and_index_player, safe_edit_or_send
from app.bot.keyboards import ai_menu_kb, back_home_kb, cancel_kb
from app.bot.states import AIStates
from app.core.security import esc
from app.db.models import User
from app.i18n import t
from app.services.ai_manager import (
    apply_nl_instruction,
    evaluate_village_and_build_queue,
    format_ai_daily_report,
    format_ai_priorities,
    format_ai_status_report,
    get_or_create_ai_config,
    list_ai_tasks,
)
from app.services.coc_api import CoCApiClient
from app.services.coc_api.models import PlayerSummary

router = Router(name="ai_auto")


async def _try_fetch_player(
    session: AsyncSession, coc: CoCApiClient, tag: str
) -> PlayerSummary | None:
    if not coc.is_configured:
        return None
    try:
        summary, _ = await fetch_and_index_player(session, coc, tag, snapshot_gap_minutes=15)
        return summary
    except Exception:
        return None


async def _require_tag(target: CallbackQuery | Message, db_user: User, lang: str) -> str | None:
    tag = db_user.active_player_tag
    if not tag:
        await safe_edit_or_send(target, t("need_account_first", lang), reply_markup=back_home_kb(lang))
        return None
    return tag


@router.callback_query(F.data == "ai:menu")
@router.callback_query(F.data == "ai:status")
@router.message(Command("status"))
async def handle_ai_status(
    event: CallbackQuery | Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    lang: str,
) -> None:
    await state.clear()
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    text = await format_ai_status_report(session, cfg, lang)
    await safe_edit_or_send(event, text, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.callback_query(F.data == "ai:start")
@router.message(Command("start_auto"))
async def handle_start_auto(
    event: CallbackQuery | Message,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    cfg.mode = "active"
    await session.commit()
    summary = await _try_fetch_player(session, coc, tag)
    await evaluate_village_and_build_queue(session, cfg, summary, lang=lang)
    notice = (
        "🟢 تم تشغيل <b>المدير الذكي</b> لوضع التخطيط والمراقبة والتحقق التلقائي.\n\n"
        "<i>ملاحظة صريحة: إجراءات اللعب داخل Clash of Clans (جمع الموارد، الترقية، التدريب، الهجوم) "
        "غير متاحة عبر API الرسمي وممنوعة بشروط سوبرسيل، لذا تُسجَّل كـ <code>BLOCKED_UNSUPPORTED</code> "
        "ويتولى البوت جدولة التخطيط والتحقق التلقائي من أي ترقية فعلية فور ظهورها في API.</i>\n\n"
        if lang == "ar"
        else "🟢 <b>AI Manager started</b> in automated planning, monitoring & verification mode.\n\n"
        "<i>Transparency note: In-game actions (collecting, upgrading, training, attacking) are "
        "unavailable via the official API and prohibited by Supercell ToS, so they are listed as "
        "<code>BLOCKED_UNSUPPORTED</code> while the bot actively plans and verifies real API changes.</i>\n\n"
    )
    status = await format_ai_status_report(session, cfg, lang)
    await safe_edit_or_send(event, notice + status, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.callback_query(F.data == "ai:stop")
@router.message(Command("stop_auto"))
async def handle_stop_auto(
    event: CallbackQuery | Message, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    cfg.mode = "stopped"
    await session.commit()
    msg = "🔴 تم إيقاف المدير الذكي." if lang == "ar" else "🔴 AI Manager stopped."
    await safe_edit_or_send(event, msg, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.callback_query(F.data == "ai:pause")
@router.message(Command("pause"))
async def handle_pause(
    event: CallbackQuery | Message, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    cfg.mode = "paused"
    await session.commit()
    msg = "🟡 تم إيقاف المدير الذكي مؤقتاً." if lang == "ar" else "🟡 AI Manager paused."
    await safe_edit_or_send(event, msg, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.message(Command("resume"))
async def handle_resume(
    message: Message, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    tag = await _require_tag(message, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    cfg.mode = "active"
    await session.commit()
    summary = await _try_fetch_player(session, coc, tag)
    await evaluate_village_and_build_queue(session, cfg, summary, lang=lang)
    status = await format_ai_status_report(session, cfg, lang)
    await message.answer(
        ("▶️ تم استئناف المدير الذكي.\n\n" if lang == "ar" else "▶️ AI Manager resumed.\n\n") + status,
        reply_markup=ai_menu_kb(cfg.mode, lang),
    )


@router.callback_query(F.data == "ai:priorities")
@router.message(Command("priorities"))
async def handle_priorities(
    event: CallbackQuery | Message,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    tasks = await list_ai_tasks(session, db_user.id, tag)
    if not tasks:
        summary = await _try_fetch_player(session, coc, tag)
        tasks = await evaluate_village_and_build_queue(session, cfg, summary, lang=lang)
    text = format_ai_priorities(cfg, tasks, lang)
    await safe_edit_or_send(event, text, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.callback_query(F.data == "ai:daily")
@router.message(Command("daily_report"))
async def handle_daily_report(
    event: CallbackQuery | Message,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    tag = await _require_tag(event, db_user, lang)
    if not tag:
        return
    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    summary = await _try_fetch_player(session, coc, tag)
    tasks = await evaluate_village_and_build_queue(session, cfg, summary, lang=lang)
    text = format_ai_daily_report(cfg, tasks, lang)
    await safe_edit_or_send(event, text, reply_markup=ai_menu_kb(cfg.mode, lang))


@router.callback_query(F.data == "ai:instruct")
async def cb_ask_instruction(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(AIStates.waiting_instruction)
    prompt = (
        "🗣️ أرسل أمرك باللغة الطبيعية (عربي أو إنجليزي)، أمثلة:\n"
        "• <code>ركز على الزراعة وتطوير الدفاعات</code>\n"
        "• <code>وفر الجواهر</code>\n"
        "• <code>ركز على تطوير الجيش</code>\n"
        "• <code>جهز استراتيجية هجوم</code>"
        if lang == "ar"
        else "🗣️ Send a natural-language instruction, examples:\n"
        "• <code>Focus on farming and upgrading defenses.</code>\n"
        "• <code>Save gems.</code>\n"
        "• <code>Prioritize army development.</code>\n"
        "• <code>Prepare an attack strategy.</code>"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="ai:menu"))


@router.message(AIStates.waiting_instruction)
@router.message(F.text & ~F.text.startswith("/"))
async def msg_natural_language(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    # Do not hijack messages when the user has no active account and isn't explicitly in AIStates
    current_state = await state.get_state()
    if current_state is not None and current_state != AIStates.waiting_instruction.state:
        return
    text = (message.text or "").strip()
    if not text:
        return
    tag = db_user.active_player_tag
    if not tag:
        if current_state == AIStates.waiting_instruction.state:
            await state.clear()
            await message.answer(t("need_account_first", lang), reply_markup=back_home_kb(lang))
        return

    cfg = await get_or_create_ai_config(session, db_user.id, tag)
    summary = await _try_fetch_player(session, coc, tag)
    parsed, tasks = await apply_nl_instruction(session, cfg, text, summary, lang=lang)
    await state.clear()

    if not parsed.matched_intents:
        reply = (
            "ℹ️ تم تسجيل توجيهك، لكن لم يتم رصد كلمات أولوية معروفة (مثل: زراعة، دفاعات، جدران، أبطال، جيش، جواهر، استراتيجية هجوم).\n\n"
            if lang == "ar"
            else "ℹ️ Directive saved, though no specific priority keyword was detected (e.g., farming, defenses, walls, heroes, army, gems, attack strategy).\n\n"
        )
    else:
        intents = ", ".join(parsed.matched_intents)
        reply = (
            f"🧠 <b>تم فهم التوجيه وإعادة حساب الأولويات:</b> <code>{esc(intents)}</code>\n"
            if lang == "ar"
            else f"🧠 <b>Directive parsed & priorities recalculated:</b> <code>{esc(intents)}</code>\n"
        )

    if parsed.request_gameplay_automation:
        reply += (
            "\n⚠️ <b>تنبيه صريح بخصوص اللعب التلقائي:</b>\n"
            "لا يوجد أي API رسمي أو مصرح به من سوبرسيل يسمح بتولي القرية أو جمع الموارد أو تطوير المباني/الجدران أو الهجوم دون تدخل بشري. "
            "استخدام بوتات اللعب يؤدي إلى <b>حظر دائم للحساب</b> بموجب شروط خدمة سوبرسيل. "
            "لهذا تم تسجيل مهام اللعب المباشر كـ <code>BLOCKED_UNSUPPORTED</code>، مع تشغيل التخطيط والتحقق التلقائي الحقيقي عبر API الرسمي.\n"
            if lang == "ar"
            else "\n⚠️ <b>Honest notice on autonomous gameplay:</b>\n"
            "Supercell provides NO authorized API to play the game, collect resources, start upgrades, or attack automatically. "
            "Gameplay bots violate ToS and cause <b>permanent bans</b>. Direct in-game actions are marked "
            "<code>BLOCKED_UNSUPPORTED</code> while real API monitoring & planning remain active.\n"
        )

    if parsed.request_attack_strategy and cfg.recommended_army:
        reply += "\n" + cfg.recommended_army + "\n"

    reply += "\n" + format_ai_priorities(cfg, tasks, lang)
    await message.answer(reply, reply_markup=ai_menu_kb(cfg.mode, lang))
