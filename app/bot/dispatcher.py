from __future__ import annotations

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.bot.handlers import (
    accounts,
    admin,
    ai_auto,
    common,
    development,
    monitoring,
    player,
    rankings,
    search,
    store,
    wars,
)
from app.bot.middlewares import AppContextMiddleware
from app.cache.redis_client import CacheManager
from app.config import Settings
from app.db.session import Database
from app.services.coc_api import CoCApiClient


def create_dispatcher(
    *,
    settings: Settings,
    db: Database,
    cache: CacheManager,
    coc: CoCApiClient,
) -> Dispatcher:
    storage = RedisStorage(redis=cache.redis) if cache.redis is not None else MemoryStorage()
    dp = Dispatcher(storage=storage)
    dp["coc"] = coc
    dp["settings"] = settings

    middleware = AppContextMiddleware(db=db, cache=cache, settings=settings)
    dp.message.outer_middleware(middleware)
    dp.callback_query.outer_middleware(middleware)

    # Register modular routers (ai_auto last so specific FSM states run first)
    dp.include_router(common.router)
    dp.include_router(accounts.router)
    dp.include_router(player.router)
    dp.include_router(rankings.router)
    dp.include_router(wars.router)
    dp.include_router(search.router)
    dp.include_router(development.router)
    dp.include_router(monitoring.router)
    dp.include_router(store.router)
    dp.include_router(admin.router)
    dp.include_router(ai_auto.router)
    return dp
