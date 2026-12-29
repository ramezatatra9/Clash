from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.cache.redis_client import CacheManager
from app.config import Settings
from app.db.repositories import get_or_create_user, log_error
from app.db.session import Database
from app.i18n import t

logger = logging.getLogger(__name__)


class AppContextMiddleware(BaseMiddleware):
    """Injects DB session, User row, language, CoC client, settings, and guards banned/throttled users."""

    def __init__(self, *, db: Database, cache: CacheManager, settings: Settings) -> None:
        self._db = db
        self._cache = cache
        self._settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None:
            return await handler(event, data)

        # Gentle per-user anti-spam throttling (25 actions per 10s)
        allowed = await self._cache.check_rate_limit(f"u:{tg_user.id}", limit=25, window_seconds=10)
        if not allowed:
            if isinstance(event, CallbackQuery):
                await event.answer("⏳ Please slow down.", show_alert=False)
            return None

        async with self._db.session() as session:
            user = await get_or_create_user(
                session,
                tg_user.id,
                username=tg_user.username,
                full_name=tg_user.full_name or "",
                default_language=self._settings.default_language,
                default_location_id=self._settings.default_location_id,
            )
            if user.is_banned and tg_user.id not in self._settings.admin_ids:
                msg = t("err_banned", user.language)
                if isinstance(event, CallbackQuery):
                    await event.answer(msg, show_alert=True)
                elif isinstance(event, Message):
                    await event.answer(msg)
                return None

            data["session"] = session
            data["db_user"] = user
            data["lang"] = user.language
            data["is_admin"] = tg_user.id in self._settings.admin_ids

            try:
                return await handler(event, data)
            except Exception as exc:
                logger.exception("Unhandled error in handler for user %s: %s", tg_user.id, exc)
                try:
                    await log_error(
                        session,
                        source=type(event).__name__,
                        error_type=type(exc).__name__,
                        message=str(exc),
                        user_telegram_id=tg_user.id,
                    )
                except Exception:
                    pass
                err_text = t("err_generic", user.language)
                if isinstance(event, CallbackQuery):
                    try:
                        await event.answer(err_text, show_alert=True)
                    except Exception:
                        pass
                elif isinstance(event, Message):
                    await event.answer(err_text)
                return None
