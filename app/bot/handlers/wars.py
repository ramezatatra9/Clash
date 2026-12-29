from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.formatters import (
    format_capital_raids,
    format_clan_leader_dashboard,
    format_current_war,
    format_war_log,
)
from app.bot.handlers.helpers import coc_error_text, safe_edit_or_send
from app.bot.keyboards import back_home_kb, cancel_kb
from app.bot.states import QueryStates
from app.core.security import normalize_tag
from app.db.models import User
from app.db.repositories import upsert_indexed_player
from app.i18n import t
from app.services.coc_api import CoCApiClient

router = Router(name="wars_and_leader")


async def _show_leader(target: CallbackQuery | Message, session: AsyncSession, coc: CoCApiClient, tag: str, lang: str) -> None:
    try:
        clan_resp = await coc.get_clan(tag)
        mem_resp = await coc.get_clan_members(tag)
    except Exception as exc:
        await safe_edit_or_send(target, coc_error_text(exc, lang), reply_markup=back_home_kb(lang))
        return
    clan = clan_resp.data
    members = mem_resp.data.get("items") or []
    # Index clan members to improve local player-name search
    for m in members[:50]:
        if m.get("tag") and m.get("name"):
            await upsert_indexed_player(
                session,
                tag=m["tag"],
                name=m["name"],
                town_hall_level=m.get("townHallLevel"),
                trophies=int(m.get("trophies", 0) or 0),
                clan_tag=clan.get("tag"),
                clan_name=clan.get("name"),
            )
    await safe_edit_or_send(
        target, format_clan_leader_dashboard(clan, members, lang), reply_markup=back_home_kb(lang)
    )


async def _show_current_war(target: CallbackQuery | Message, coc: CoCApiClient, tag: str, lang: str) -> None:
    try:
        resp = await coc.get_current_war(tag)
    except Exception as exc:
        await safe_edit_or_send(target, coc_error_text(exc, lang), reply_markup=back_home_kb(lang))
        return
    await safe_edit_or_send(target, format_current_war(resp.data, lang), reply_markup=back_home_kb(lang))


async def _show_war_log(target: CallbackQuery | Message, coc: CoCApiClient, tag: str, lang: str) -> None:
    try:
        resp = await coc.get_war_log(tag, limit=10)
    except Exception as exc:
        await safe_edit_or_send(target, coc_error_text(exc, lang, is_warlog=True), reply_markup=back_home_kb(lang))
        return
    await safe_edit_or_send(
        target, format_war_log(resp.data.get("items") or [], tag, lang), reply_markup=back_home_kb(lang)
    )


async def _show_capital(target: CallbackQuery | Message, coc: CoCApiClient, tag: str, lang: str) -> None:
    try:
        resp = await coc.get_capital_raid_seasons(tag, limit=3)
    except Exception as exc:
        await safe_edit_or_send(target, coc_error_text(exc, lang), reply_markup=back_home_kb(lang))
        return
    await safe_edit_or_send(
        target, format_capital_raids(resp.data.get("items") or [], tag, lang), reply_markup=back_home_kb(lang)
    )


@router.callback_query(F.data == "lead:menu")
async def cb_leader(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, coc: CoCApiClient, lang: str
) -> None:
    if db_user.active_clan_tag:
        await _show_leader(call, session, coc, db_user.active_clan_tag, lang)
        return
    await state.set_state(QueryStates.waiting_leader_clan_tag)
    await safe_edit_or_send(call, t("need_clan_first", lang) + "\n\n" + t("prompt_clan_tag", lang), reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_leader_clan_tag)
async def msg_leader_tag(
    message: Message, state: FSMContext, session: AsyncSession, coc: CoCApiClient, lang: str
) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await _show_leader(message, session, coc, tag, lang)


@router.callback_query(F.data == "war:current")
async def cb_current_war(call: CallbackQuery, state: FSMContext, db_user: User, coc: CoCApiClient, lang: str) -> None:
    if db_user.active_clan_tag:
        await _show_current_war(call, coc, db_user.active_clan_tag, lang)
        return
    await state.set_state(QueryStates.waiting_war_clan_tag)
    await safe_edit_or_send(call, t("prompt_clan_tag", lang), reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_war_clan_tag)
async def msg_war_tag(message: Message, state: FSMContext, coc: CoCApiClient, lang: str) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await _show_current_war(message, coc, tag, lang)


@router.callback_query(F.data == "war:log")
async def cb_war_log(call: CallbackQuery, state: FSMContext, db_user: User, coc: CoCApiClient, lang: str) -> None:
    if db_user.active_clan_tag:
        await _show_war_log(call, coc, db_user.active_clan_tag, lang)
        return
    await state.set_state(QueryStates.waiting_warlog_clan_tag)
    await safe_edit_or_send(call, t("prompt_clan_tag", lang), reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_warlog_clan_tag)
async def msg_warlog_tag(message: Message, state: FSMContext, coc: CoCApiClient, lang: str) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await _show_war_log(message, coc, tag, lang)


@router.callback_query(F.data == "cap:menu")
async def cb_capital(call: CallbackQuery, state: FSMContext, db_user: User, coc: CoCApiClient, lang: str) -> None:
    if db_user.active_clan_tag:
        await _show_capital(call, coc, db_user.active_clan_tag, lang)
        return
    await state.set_state(QueryStates.waiting_capital_clan_tag)
    await safe_edit_or_send(call, t("prompt_clan_tag", lang), reply_markup=cancel_kb(lang))


@router.message(QueryStates.waiting_capital_clan_tag)
async def msg_capital_tag(message: Message, state: FSMContext, coc: CoCApiClient, lang: str) -> None:
    try:
        tag = normalize_tag(message.text or "")
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang))
        return
    await state.clear()
    await _show_capital(message, coc, tag, lang)
