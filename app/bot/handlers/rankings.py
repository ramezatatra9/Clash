from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.bot.formatters import format_rankings
from app.bot.handlers.helpers import coc_error_text, safe_edit_or_send
from app.bot.keyboards import back_home_kb, locations_kb, rankings_kb
from app.db.models import User
from app.services.coc_api import CoCApiClient

router = Router(name="rankings")


async def _show_ranking(
    call: CallbackQuery, coc: CoCApiClient, kind: str, location_id: str, lang: str
) -> None:
    try:
        if kind == "players":
            resp = await coc.get_player_rankings(location_id, limit=15)
        elif kind == "clans":
            resp = await coc.get_clan_rankings(location_id, limit=15)
        elif kind == "bb_players":
            resp = await coc.get_builder_player_rankings(location_id, limit=15)
        else:
            resp = await coc.get_capital_rankings(location_id, limit=15)
    except Exception as exc:
        await safe_edit_or_send(call, coc_error_text(exc, lang), reply_markup=back_home_kb(lang))
        return
    text = format_rankings(resp.data.get("items") or [], kind, location_id, lang)
    await safe_edit_or_send(call, text, reply_markup=rankings_kb(kind, location_id, lang))


@router.callback_query(F.data == "rank:players")
async def cb_rank_players(call: CallbackQuery, coc: CoCApiClient, db_user: User, lang: str) -> None:
    await _show_ranking(call, coc, "players", db_user.default_location_id, lang)


@router.callback_query(F.data == "rank:clans")
async def cb_rank_clans(call: CallbackQuery, coc: CoCApiClient, db_user: User, lang: str) -> None:
    await _show_ranking(call, coc, "clans", db_user.default_location_id, lang)


@router.callback_query(F.data.startswith("rank:show:"))
async def cb_rank_show(call: CallbackQuery, coc: CoCApiClient, lang: str) -> None:
    _, _, kind, loc_id = call.data.split(":", 3)
    await _show_ranking(call, coc, kind, loc_id, lang)


@router.callback_query(F.data.startswith("rank:locs:"))
async def cb_rank_locs(call: CallbackQuery, lang: str) -> None:
    kind = call.data.split(":", 2)[2]
    prompt = "🌍 اختر المنطقة لعرض المتصدرين:" if lang == "ar" else "🌍 Select region for leaderboard:"
    await safe_edit_or_send(
        call, prompt, reply_markup=locations_kb(lang, prefix=f"rank:show:{kind}:", back_cb=f"rank:{kind}" if kind in {"players", "clans"} else "rank:players")
    )
