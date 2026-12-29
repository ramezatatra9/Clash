from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

from app.bot.dispatcher import create_dispatcher
from app.cache.redis_client import CacheManager
from app.config import get_settings
from app.core.logging import setup_logging
from app.db.repositories import ensure_default_services, log_api_usage
from app.db.session import Database
from app.scheduler.jobs import build_scheduler
from app.services.coc_api import CoCApiClient

logger = logging.getLogger(__name__)

BOT_COMMANDS = [
    BotCommand(command="start", description="القائمة الرئيسية / Main menu"),
    BotCommand(command="menu", description="عرض القائمة / Show menu"),
    BotCommand(command="help", description="عرض الأوامر / Show commands"),
    BotCommand(command="lang", description="تبديل اللغة / Switch language"),
    BotCommand(command="cancel", description="إلغاء العملية / Cancel input"),
    BotCommand(command="start_auto", description="تشغيل المدير الذكي / Start AI Manager"),
    BotCommand(command="stop_auto", description="إيقاف المدير الذكي / Stop AI Manager"),
    BotCommand(command="pause", description="إيقاف مؤقت / Pause AI Manager"),
    BotCommand(command="resume", description="استئناف / Resume AI Manager"),
    BotCommand(command="status", description="حالة المهام / AI status"),
    BotCommand(command="priorities", description="قائمة الأولويات / Priority queue"),
    BotCommand(command="daily_report", description="التقرير اليومي / Daily report"),
]


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    if not settings.is_bot_configured:
        raise RuntimeError(
            "BOT_TOKEN is missing or still set to a placeholder. Set BOT_TOKEN in .env."
        )

    db = Database(settings.database_url)
    await db.create_tables()
    async with db.session() as session:
        await ensure_default_services(session)

    cache = CacheManager(settings.redis_url)
    await cache.connect()

    async def usage_logger(group: str, status_code: int, cache_hit: bool, latency_ms: int) -> None:
        async with db.session() as sess:
            await log_api_usage(sess, group, status_code, cache_hit, latency_ms)

    coc = CoCApiClient(
        token=settings.coc_api_token,
        base_url=settings.coc_api_base_url,
        cache=cache,
        timeout=settings.coc_api_timeout,
        max_retries=settings.coc_api_max_retries,
        usage_logger=usage_logger,
    )

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = create_dispatcher(settings=settings, db=db, cache=cache, coc=coc)

    scheduler = None
    if settings.scheduler_enabled:
        scheduler = build_scheduler(bot=bot, db=db, coc=coc, settings=settings)
        scheduler.start()
        logger.info("Background scheduler started.")

    if not coc.is_configured:
        logger.warning(
            "COC_API_TOKEN is not configured yet. Bot menus will run and prompt admins to add the token."
        )

    logger.info("Starting Clash of Clans Telegram Bot polling...")
    try:
        try:
            await bot.set_my_commands(BOT_COMMANDS)
        except (TelegramAPIError, OSError) as cmd_exc:
            logger.warning("Failed to register Telegram bot commands: %s", cmd_exc)
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await coc.close()
        await cache.close()
        await db.close()
        await bot.session.close()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())
