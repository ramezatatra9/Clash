from __future__ import annotations

import json
import logging
import time
from typing import Any

from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class CacheManager:
    """Async Redis cache with stale-fallback keys and graceful in-memory backup."""

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._redis: Redis | None = None
        self._memory: dict[str, tuple[float, str]] = {}
        self._available = False

    @property
    def redis(self) -> Redis | None:
        return self._redis if self._available else None

    async def connect(self) -> bool:
        try:
            self._redis = Redis.from_url(self._redis_url, decode_responses=True, socket_timeout=3)
            await self._redis.ping()
            self._available = True
            logger.info("Redis cache connected.")
            return True
        except Exception as exc:
            self._available = False
            logger.warning("Redis unavailable (%s); falling back to in-memory cache.", exc)
            return False

    async def close(self) -> None:
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
        self._redis = None
        self._available = False

    async def get_json(self, key: str) -> Any | None:
        if self._available and self._redis is not None:
            try:
                raw = await self._redis.get(key)
                if raw is not None:
                    return json.loads(raw)
                return None
            except Exception as exc:
                logger.warning("Redis get failed for %s: %s", key, exc)

        entry = self._memory.get(key)
        if not entry:
            return None
        expires_at, raw = entry
        if expires_at < time.monotonic():
            self._memory.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        payload = json.dumps(value, ensure_ascii=False, default=str)
        if self._available and self._redis is not None:
            try:
                await self._redis.set(key, payload, ex=max(1, ttl_seconds))
                return
            except Exception as exc:
                logger.warning("Redis set failed for %s: %s", key, exc)

        # Bound in-memory cache size to avoid unbounded growth
        if len(self._memory) > 2000:
            now = time.monotonic()
            expired = [k for k, (exp, _) in self._memory.items() if exp < now]
            for k in expired:
                self._memory.pop(k, None)
            if len(self._memory) > 2000:
                self._memory.clear()
        self._memory[key] = (time.monotonic() + max(1, ttl_seconds), payload)

    async def delete(self, key: str) -> None:
        if self._available and self._redis is not None:
            try:
                await self._redis.delete(key)
            except Exception:
                pass
        self._memory.pop(key, None)

    async def check_rate_limit(self, bucket: str, limit: int, window_seconds: int) -> bool:
        """Return True if request is allowed, False if throttled."""
        key = f"rl:{bucket}"
        if self._available and self._redis is not None:
            try:
                count = await self._redis.incr(key)
                if count == 1:
                    await self._redis.expire(key, window_seconds)
                return count <= limit
            except Exception:
                pass
        now = time.monotonic()
        entry = self._memory.get(key)
        if not entry or entry[0] < now:
            self._memory[key] = (now + window_seconds, "1")
            return True
        count = int(entry[1]) + 1
        self._memory[key] = (entry[0], str(count))
        return count <= limit
