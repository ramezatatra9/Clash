from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import POPULAR_LOCATIONS
from app.core.exceptions import (
    CoCApiError,
    CoCForbiddenError,
    CoCMaintenanceError,
    CoCNotConfiguredError,
    CoCNotFoundError,
    CoCRateLimitError,
    InvalidTagError,
)
from app.db.repositories import record_player_snapshot, upsert_indexed_player
from app.i18n import t
from app.services.coc_api import CoCApiClient
from app.services.coc_api.models import PlayerSummary


def location_display_name(location_id: str, lang: str = "ar") -> str:
    for lid, ar, en in POPULAR_LOCATIONS:
        if lid == location_id:
            return ar if lang == "ar" else en
    return location_id


async def safe_edit_or_send(
    target: CallbackQuery | Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if isinstance(target, CallbackQuery):
        if target.message is not None:
            try:
                await target.message.edit_text(text, reply_markup=reply_markup)
                await target.answer()
                return
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    await target.answer()
                    return
            await target.message.answer(text, reply_markup=reply_markup)
        await target.answer()
    else:
        await target.answer(text, reply_markup=reply_markup)


def coc_error_text(exc: Exception, lang: str = "ar", *, is_warlog: bool = False) -> str:
    if isinstance(exc, InvalidTagError):
        return t("err_invalid_tag", lang)
    if isinstance(exc, CoCNotConfiguredError):
        return t("err_not_configured", lang)
    if isinstance(exc, CoCNotFoundError):
        return t("err_not_found", lang)
    if isinstance(exc, CoCForbiddenError):
        if is_warlog and (exc.reason or "").lower() == "accessdenied":
            return t("err_private_warlog", lang)
        return t("err_forbidden", lang)
    if isinstance(exc, CoCRateLimitError):
        return t("err_rate_limit", lang)
    if isinstance(exc, CoCMaintenanceError):
        return t("err_maintenance", lang)
    if isinstance(exc, CoCApiError):
        return t("err_generic", lang)
    return t("err_generic", lang)


async def fetch_and_index_player(
    session: AsyncSession,
    coc: CoCApiClient,
    tag: str,
    *,
    force_refresh: bool = False,
    snapshot_gap_minutes: int = 30,
) -> tuple[PlayerSummary, bool]:
    resp = await coc.get_player(tag, force_refresh=force_refresh)
    summary = PlayerSummary.from_api(resp.data)
    await upsert_indexed_player(
        session,
        tag=summary.tag,
        name=summary.name,
        town_hall_level=summary.town_hall_level,
        trophies=summary.trophies,
        clan_tag=summary.clan_tag,
        clan_name=summary.clan_name,
    )
    await record_player_snapshot(session, summary, min_gap_minutes=snapshot_gap_minutes)
    return summary, resp.from_stale_cache
