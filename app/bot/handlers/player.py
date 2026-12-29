from __future__ import annotations

import json

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.formatters import (
    format_account_age,
    format_achievements,
    format_builder_base,
    format_comparison,
    format_diff_report,
    format_heroes_and_army,
    format_player_profile,
)
from app.bot.handlers.helpers import coc_error_text, fetch_and_index_player, safe_edit_or_send
from app.bot.keyboards import back_home_kb, cancel_kb, player_actions_kb, village_menu_kb
from app.bot.states import AccountStates, QueryStates, VillageStates
from app.core.security import esc, normalize_tag
from app.db.models import PlayerAccount, PlayerSnapshot, User
from app.db.repositories import (
    add_builder_slot,
    add_manual_entry,
    get_player_snapshots,
    list_builder_slots,
    list_manual_entries,
    list_user_accounts,
)
from app.i18n import t
from app.services.analytics import (
    compute_snapshot_diff,
    estimate_account_age,
    summarize_village_export_json,
)
from app.services.coc_api import CoCApiClient

router = Router(name="player")


async def _render_player_section(
    target: CallbackQuery | Message,
    session: AsyncSession,
    coc: CoCApiClient,
    db_user: User,
    lang: str,
    tag: str,
    section: str,
    *,
    force_refresh: bool = False,
) -> None:
    try:
        summary, stale = await fetch_and_index_player(
            session, coc, tag, force_refresh=force_refresh, snapshot_gap_minutes=0 if force_refresh else 60
        )
    except Exception as exc:
        await safe_edit_or_send(target, coc_error_text(exc, lang), reply_markup=back_home_kb(lang))
        return

    if section == "profile":
        text = format_player_profile(summary, lang, stale=stale)
    elif section == "army":
        text = format_heroes_and_army(summary, lang)
    elif section == "bb":
        text = format_builder_base(summary, lang)
    elif section == "ach":
        text = format_achievements(summary, lang)
    elif section == "age":
        first_snap = await session.scalar(
            select(PlayerSnapshot)
            .where(PlayerSnapshot.player_tag == summary.tag)
            .order_by(asc(PlayerSnapshot.captured_at))
            .limit(1)
        )
        acc = await session.scalar(
            select(PlayerAccount).where(
                PlayerAccount.user_id == db_user.id, PlayerAccount.player_tag == summary.tag
            )
        )
        est = estimate_account_age(
            summary,
            first_seen_at=first_snap.captured_at if first_snap else None,
            lang=lang,
        )
        text = format_account_age(
            summary, est, confirmed_date=acc.confirmed_creation_date if acc else None, lang=lang
        )
    elif section == "prog":
        snaps = await get_player_snapshots(session, summary.tag, limit=5)
        if len(snaps) < 2:
            text = (
                f"📈 <b>تتبع التقدم — {esc(summary.name)}</b>\n\n"
                "تم تسجيل أول لقطة الآن. عد لاحقاً أو فعّل المراقبة لرؤية الفروقات والترقيات!"
                if lang == "ar"
                else f"📈 <b>Progress Tracking — {esc(summary.name)}</b>\n\n"
                "First snapshot captured! Check back later or enable monitoring to see diffs and upgrades."
            )
        else:
            diff = compute_snapshot_diff(snaps[1], summary)
            text = format_diff_report(summary, diff, lang)
    else:
        text = format_player_profile(summary, lang, stale=stale)

    await safe_edit_or_send(target, text, reply_markup=player_actions_kb(summary.tag, lang))


# ---------- Section 3: Player Profile ----------

@router.callback_query(F.data == "player:menu")
async def cb_player_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    if db_user.active_player_tag:
        await _render_player_section(call, session, coc, db_user, lang, db_user.active_player_tag, "profile")
        return
    await state.set_state(QueryStates.waiting_player_tag)
    await safe_edit_or_send(call, t("prompt_player_tag", lang), reply_markup=cancel_kb(lang))


@router.callback_query(F.data == "player:ask")
async def cb_player_ask(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(QueryStates.waiting_player_tag)
    await safe_edit_or_send(call, t("prompt_player_tag", lang), reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_player_tag)
async def msg_player_tag(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await _render_player_section(message, session, coc, db_user, lang, tag, "profile")


@router.callback_query(F.data.startswith("player:tag:"))
async def cb_player_tag(
    call: CallbackQuery, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    tag = call.data.split(":", 2)[2]
    await _render_player_section(call, session, coc, db_user, lang, tag, "profile")


@router.callback_query(F.data.startswith("player:refresh:"))
async def cb_player_refresh(
    call: CallbackQuery, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    tag = call.data.split(":", 2)[2]
    await _render_player_section(call, session, coc, db_user, lang, tag, "profile", force_refresh=True)


# ---------- Sections 7, 9, 11, 12, 13 ----------

@router.callback_query(F.data.in_({"bb:menu", "age:menu", "prog:menu", "army:menu", "ach:menu"}))
async def cb_section_active(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    section = call.data.split(":", 1)[0]
    if not db_user.active_player_tag:
        await state.set_state(QueryStates.waiting_player_tag)
        await safe_edit_or_send(call, t("need_account_first", lang) + "\n\n" + t("prompt_player_tag", lang), reply_markup=cancel_kb(lang))
        return
    await _render_player_section(call, session, coc, db_user, lang, db_user.active_player_tag, section)


@router.callback_query(F.data.regexp(r"^(bb|age|prog|army|ach):tag:"))
async def cb_section_by_tag(
    call: CallbackQuery, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    section, _, tag = call.data.split(":", 2)
    await _render_player_section(call, session, coc, db_user, lang, tag, section)


# ---------- Section 8: Village Inspection ([API] + [USER]) ----------

@router.callback_query(F.data == "vil:menu")
async def cb_village_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    tag = db_user.active_player_tag
    if not tag:
        await safe_edit_or_send(call, t("need_account_first", lang), reply_markup=back_home_kb(lang))
        return
    entries = await list_manual_entries(session, db_user.id, tag)
    slots = await list_builder_slots(session, db_user.id, tag)
    entry_lines = [
        f"• [{esc(e.category)}] <b>{esc(e.item_name)}</b>: {e.current_value:,}/{e.target_value:,} {esc(e.unit or '')}"
        for e in entries[:8]
    ] or ["• —"]
    slot_lines = [
        f"• <b>{esc(s.slot_label)}</b>: {esc(s.task_name)}"
        + (f" ({s.finishes_at.strftime('%Y-%m-%d %H:%M UTC')})" if s.finishes_at else "")
        for s in slots[:6]
    ] or ["• —"]

    if lang == "ar":
        text = (
            f"8️⃣ <b>فحص القرية — {esc(tag)}</b>\n\n"
            "ℹ️ <i>لا يتيح API الرسمي تفاصيل المباني أو الموارد أو مؤقتات البناة مباشرة؛ "
            "لذا يتم الفصل بوضوح بين بيانات <code>[API]</code> والإدخال اليدوي <code>[USER]</code>.</i>\n\n"
            "🧱 <b>إدخالات القرية اليدوية [USER]:</b>\n" + "\n".join(entry_lines) + "\n\n"
            "👷 <b>العمال المسجلون [USER]:</b>\n" + "\n".join(slot_lines)
        )
    else:
        text = (
            f"8️⃣ <b>Village Inspection — {esc(tag)}</b>\n\n"
            "ℹ️ <i>The official API does not expose live buildings, exact resources, or builder timers. "
            "Official <code>[API]</code> data is clearly separated from manual <code>[USER]</code> tracking.</i>\n\n"
            "🧱 <b>Manual Village Entries [USER]:</b>\n" + "\n".join(entry_lines) + "\n\n"
            "👷 <b>Tracked Builders [USER]:</b>\n" + "\n".join(slot_lines)
        )
    await safe_edit_or_send(call, text, reply_markup=village_menu_kb(lang))


@router.callback_query(F.data == "vil:add_manual")
async def cb_add_manual(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(VillageStates.waiting_manual_entry)
    prompt = (
        "أرسل الإدخال بالصيغة:\n<code>الفئة | الاسم | الحالي | الهدف</code>\n"
        "مثال: <code>wall | أسوار مستوى 16 | 120 | 325</code>\n"
        "أو: <code>resource | ذهب التطوير | 5000000 | 18000000</code>"
        if lang == "ar"
        else "Send entry as:\n<code>category | name | current | target</code>\n"
        "Example: <code>wall | Level 16 Walls | 120 | 325</code>"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="vil:menu"))


@router.message(VillageStates.waiting_manual_entry)
async def msg_add_manual(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = db_user.active_player_tag
    if not tag:
        await state.clear()
        await message.answer(t("need_account_first", lang))
        return
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 4:
        await message.answer("⚠️ الصيغة: <code>category | name | current | target</code>")
        return
    try:
        cur = int(parts[2].replace(",", ""))
        tgt = int(parts[3].replace(",", ""))
    except ValueError:
        await message.answer("⚠️ القيم يجب أن تكون أرقاماً.")
        return
    await add_manual_entry(
        session, user_id=db_user.id, player_tag=tag, category=parts[0][:30], item_name=parts[1][:110],
        current_value=cur, target_value=tgt,
    )
    await state.clear()
    await message.answer(t("saved", lang), reply_markup=village_menu_kb(lang))


@router.callback_query(F.data == "vil:add_builder")
async def cb_add_builder(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(VillageStates.waiting_builder_slot)
    prompt = (
        "👷 أرسل بيانات العامل بالصيغة:\n<code>العامل 1 | ترقية مدفع النسر | 2026-12-31 18:00</code>"
        if lang == "ar"
        else "👷 Send builder slot as:\n<code>Builder 1 | Eagle Artillery Lv6 | 2026-12-31 18:00</code>"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="vil:menu"))


@router.message(VillageStates.waiting_builder_slot)
async def msg_add_builder(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    from datetime import datetime, timezone

    tag = db_user.active_player_tag
    if not tag:
        await state.clear()
        await message.answer(t("need_account_first", lang))
        return
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("⚠️ <code>Builder 1 | Task | YYYY-MM-DD HH:MM</code>")
        return
    finishes_at = None
    if len(parts) >= 3 and parts[2]:
        try:
            finishes_at = datetime.strptime(parts[2], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    await add_builder_slot(
        session, user_id=db_user.id, player_tag=tag, slot_label=parts[0][:40],
        task_name=parts[1][:110], finishes_at=finishes_at,
    )
    await state.clear()
    await message.answer(t("saved", lang), reply_markup=village_menu_kb(lang))


@router.callback_query(F.data == "vil:import_json")
async def cb_import_json(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(VillageStates.waiting_export_json)
    prompt = (
        "📄 الصق نص <b>تصدير بيانات القرية JSON</b> (من إعدادات اللعبة الرسمية ← تصدير البيانات) "
        "لعرض ملخص عددي للقراءة فقط. لا يتم حفظ أي بيانات اعتماد."
        if lang == "ar"
        else "📄 Paste your optional in-game <b>Village Data Export JSON</b> for a read-only summary. "
        "No credentials or automation are used."
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="vil:menu"))


@router.message(VillageStates.waiting_export_json)
async def msg_import_json(message: Message, state: FSMContext, lang: str) -> None:
    raw = (message.text or "").strip()
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("not an object")
    except Exception:
        await message.answer("⚠️ نص JSON غير صالح.")
        return
    summary = summarize_village_export_json(payload)
    await state.clear()
    text = (
        f"📄 <b>ملخص ملف القرية [USER JSON]</b>\n"
        f"🏷️ Tag: <code>{esc(summary['tag'])}</code>\n"
        f"🏠 مباني القرية: {summary['buildings']} | الفخاخ: {summary['traps']}\n"
        f"🌙 مباني البيت الليلي: {summary['buildings2']}\n"
        f"⚔️ الوحدات: {summary['units']} | التعاويذ: {summary['spells']} | الأبطال: {summary['heroes']}\n"
        f"🌳 العوائق: {summary['obstacles']} | الزينة: {summary['decos']}"
    )
    await message.answer(text, reply_markup=village_menu_kb(lang))


# ---------- Section 10: Player Comparison ----------

@router.callback_query(F.data == "cmp:menu")
async def cb_compare_start(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    accounts = await list_user_accounts(session, db_user.id)
    hint = ""
    if len(accounts) >= 2:
        hint = (
            f"\n\n💡 لديك حسابات مسجلة، يمكنك إرسال: <code>{accounts[0].player_tag} {accounts[1].player_tag}</code>"
            if lang == "ar"
            else f"\n\n💡 Tip: compare your accounts with <code>{accounts[0].player_tag} {accounts[1].player_tag}</code>"
        )
    await state.set_state(QueryStates.waiting_compare_tag1)
    prompt = (
        "🔟 أرسل تاج اللاعب الأول (أو تاجين مفصولين بمسافة):" if lang == "ar" else "🔟 Send the first player tag (or both tags separated by a space):"
    ) + hint
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_compare_tag1)
async def msg_compare_tag1(
    message: Message, state: FSMContext, session: AsyncSession, coc: CoCApiClient, lang: str
) -> None:
    tokens = (message.text or "").split()
    if len(tokens) >= 2:
        try:
            t1, t2 = normalize_tag(tokens[0]), normalize_tag(tokens[1])
            p1, _ = await fetch_and_index_player(session, coc, t1)
            p2, _ = await fetch_and_index_player(session, coc, t2)
        except Exception as exc:
            await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
            return
        await state.clear()
        await message.answer(format_comparison(p1, p2, lang), reply_markup=back_home_kb(lang))
        return
    try:
        t1 = normalize_tag(tokens[0] if tokens else "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.update_data(cmp_tag1=t1)
    await state.set_state(QueryStates.waiting_compare_tag2)
    await message.answer("📩 أرسل تاج اللاعب الثاني:" if lang == "ar" else "📩 Send the second player tag:", reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_compare_tag2)
async def msg_compare_tag2(
    message: Message, state: FSMContext, session: AsyncSession, coc: CoCApiClient, lang: str
) -> None:
    data = await state.get_data()
    t1 = data.get("cmp_tag1")
    try:
        t2 = normalize_tag(message.text or "")
        p1, _ = await fetch_and_index_player(session, coc, t1)
        p2, _ = await fetch_and_index_player(session, coc, t2)
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await message.answer(format_comparison(p1, p2, lang), reply_markup=back_home_kb(lang))


# Optional confirmed creation date command handler if triggered via AccountStates
@router.message(AccountStates.waiting_confirmed_date)
async def msg_confirmed_date(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = db_user.active_player_tag
    acc = await session.scalar(
        select(PlayerAccount).where(PlayerAccount.user_id == db_user.id, PlayerAccount.player_tag == tag)
    )
    if acc:
        acc.confirmed_creation_date = (message.text or "").strip()[:30]
        await session.commit()
    await state.clear()
    await message.answer(t("saved", lang), reply_markup=back_home_kb(lang))
