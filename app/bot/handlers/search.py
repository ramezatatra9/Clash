from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import coc_error_text, safe_edit_or_send
from app.bot.keyboards import back_home_kb, cancel_kb, nav_row, search_menu_kb
from app.bot.states import QueryStates
from app.core.security import esc
from app.db.repositories import search_indexed_players, upsert_indexed_player
from app.services.coc_api import CoCApiClient

router = Router(name="search")


@router.callback_query(F.data == "search:menu")
async def cb_search_menu(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    text = (
        "1️⃣7️⃣ <b>البحث عن لاعب بالاسم</b>\n\n"
        "<i>تنويه شفافية API:</i> لا يوفر API الرسمي نقطة بحث مباشر عن اللاعبين بالاسم فقط، لذلك نقدم:\n"
        "1) بحث فوري في <b>فهرس البوت المحلي</b> (كل اللاعبين المحللين وأعضاء الكلانات المزامَنين).\n"
        "2) بحث رسمي <b>باسم الكلان [API]</b> ثم استعراض أعضائه لاختيار اللاعب.\n"
        "3) بحث مباشر بتاج اللاعب <code>#TAG</code>."
        if lang == "ar"
        else "1️⃣7️⃣ <b>Search by Player Name</b>\n\n"
        "<i>API transparency note:</i> The official CoC API has no global player-name search endpoint, so we offer:\n"
        "1) Instant search in the <b>local bot index</b> (analyzed players & synced clan members).\n"
        "2) Official <b>Clan Name search [API]</b> → browse members.\n"
        "3) Direct lookup by <code>#TAG</code>."
    )
    await safe_edit_or_send(call, text, reply_markup=search_menu_kb(lang))


@router.callback_query(F.data == "search:player_name")
async def cb_ask_player_name(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(QueryStates.waiting_search_player_name)
    await safe_edit_or_send(
        call,
        "👤 أرسل اسم اللاعب (أو جزء منه):" if lang == "ar" else "👤 Send the player name (or part of it):",
        reply_markup=cancel_kb(lang, back_cb="search:menu"),
    )


@router.message(QueryStates.waiting_search_player_name)
async def msg_search_player_name(
    message: Message, state: FSMContext, session: AsyncSession, lang: str
) -> None:
    query = (message.text or "").strip()
    if len(query) < 2:
        await message.answer("⚠️ أرسل حرفين على الأقل." if lang == "ar" else "⚠️ Enter at least 2 characters.")
        return
    matches = await search_indexed_players(session, query, limit=15)
    await state.clear()
    if not matches:
        text = (
            "📭 لا توجد نتائج مطابقة في الفهرس المحلي حالياً. جرّب البحث باسم الكلان أو التاج."
            if lang == "ar"
            else "📭 No matching players in local index yet. Try Clan Name search or player tag."
        )
        await message.answer(text, reply_markup=search_menu_kb(lang))
        return
    b = InlineKeyboardBuilder()
    for p in matches:
        b.row(
            InlineKeyboardButton(
                text=f"{p.name} ({p.player_tag}) TH{p.town_hall_level or '?'}",
                callback_data=f"player:tag:{p.player_tag}",
            )
        )
    b.row(*nav_row(lang, back_cb="search:menu"))
    await message.answer(
        f"🔎 <b>نتائج الفهرس المحلي ({len(matches)}):</b>" if lang == "ar" else f"🔎 <b>Local Index Matches ({len(matches)}):</b>",
        reply_markup=b.as_markup(),
    )


@router.callback_query(F.data == "search:clan_name")
async def cb_ask_clan_name(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(QueryStates.waiting_search_clan_name)
    await safe_edit_or_send(
        call,
        "🏰 أرسل اسم الكلان للبحث عبر API الرسمي:" if lang == "ar" else "🏰 Send clan name to search via official API:",
        reply_markup=cancel_kb(lang, back_cb="search:menu"),
    )


@router.message(QueryStates.waiting_search_clan_name)
async def msg_search_clan_name(
    message: Message, state: FSMContext, coc: CoCApiClient, lang: str
) -> None:
    name = (message.text or "").strip()
    if len(name) < 3:
        await message.answer("⚠️ يتطلب API الرسمي 3 أحرف على الأقل لاسم الكلان." if lang == "ar" else "⚠️ Official API requires at least 3 characters.")
        return
    try:
        resp = await coc.search_clans(name=name, limit=10)
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=back_home_kb(lang, back_cb="search:menu"))
        await state.clear()
        return
    await state.clear()
    clans = resp.data.get("items") or []
    if not clans:
        await message.answer("📭 لم يتم العثور على كلانات مطابقة." if lang == "ar" else "📭 No matching clans found.", reply_markup=search_menu_kb(lang))
        return
    b = InlineKeyboardBuilder()
    for c in clans:
        b.row(
            InlineKeyboardButton(
                text=f"🏰 {c.get('name')} ({c.get('tag')}) • {c.get('members',0)}/50",
                callback_data=f"search:clan_members:{c.get('tag')}",
            )
        )
    b.row(*nav_row(lang, back_cb="search:menu"))
    await message.answer(
        "🏰 <b>اختر كلاناً لاستعراض أعضائه ومزامنتهم:</b>" if lang == "ar" else "🏰 <b>Select a clan to browse & index its members:</b>",
        reply_markup=b.as_markup(),
    )


@router.callback_query(F.data.startswith("search:clan_members:"))
async def cb_clan_members_picker(
    call: CallbackQuery, session: AsyncSession, coc: CoCApiClient, lang: str
) -> None:
    clan_tag = call.data.split(":", 2)[2]
    try:
        resp = await coc.get_clan_members(clan_tag)
    except Exception as exc:
        await safe_edit_or_send(call, coc_error_text(exc, lang), reply_markup=back_home_kb(lang, back_cb="search:menu"))
        return
    members = resp.data.get("items") or []
    for m in members[:50]:
        if m.get("tag") and m.get("name"):
            await upsert_indexed_player(
                session,
                tag=m["tag"],
                name=m["name"],
                town_hall_level=m.get("townHallLevel"),
                trophies=int(m.get("trophies", 0) or 0),
                clan_tag=clan_tag,
            )
    b = InlineKeyboardBuilder()
    for m in members[:20]:
        b.row(
            InlineKeyboardButton(
                text=f"{m.get('name')} ({m.get('tag')}) TH{m.get('townHallLevel', '?')}",
                callback_data=f"player:tag:{m.get('tag')}",
            )
        )
    b.row(*nav_row(lang, back_cb="search:menu"))
    await safe_edit_or_send(
        call,
        f"👥 <b>أعضاء الكلان ({esc(clan_tag)})</b> — اختر لاعباً لتحليله:" if lang == "ar" else f"👥 <b>Clan Members ({esc(clan_tag)})</b> — pick a player:",
        reply_markup=b.as_markup(),
    )
