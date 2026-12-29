from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from app.cache.redis_client import CacheManager
from app.core.constants import (
    TTL_CAPITAL_RAIDS,
    TTL_CLAN,
    TTL_CLAN_MEMBERS,
    TTL_CURRENT_WAR,
    TTL_CWL,
    TTL_GOLD_PASS,
    TTL_PLAYER,
    TTL_RANKINGS,
    TTL_STATIC,
    TTL_WAR_LOG,
)
from app.core.exceptions import (
    CoCApiError,
    CoCForbiddenError,
    CoCMaintenanceError,
    CoCNotConfiguredError,
    CoCNotFoundError,
    CoCRateLimitError,
)
from app.core.security import encode_tag, normalize_tag

logger = logging.getLogger(__name__)

UsageLogger = Callable[[str, int, bool, int], Awaitable[None]]

STALE_CACHE_TTL = 86400  # 24h emergency fallback for 429/503 outages


@dataclass(slots=True)
class CoCResponse:
    data: dict[str, Any]
    from_cache: bool = False
    from_stale_cache: bool = False


class CoCApiClient:
    """Async client for the Official Clash of Clans REST API with Redis caching & retries."""

    def __init__(
        self,
        *,
        token: str,
        base_url: str = "https://api.clashofclans.com/v1",
        cache: CacheManager | None = None,
        timeout: float = 15.0,
        max_retries: int = 3,
        usage_logger: UsageLogger | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token.strip()
        self._base_url = base_url.rstrip("/")
        self._cache = cache
        self._timeout = timeout
        self._max_retries = max_retries
        self._usage_logger = usage_logger
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self._token and not self._token.startswith("YOUR_"))

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Accept": "application/json",
                },
                timeout=self._timeout,
                transport=self._transport,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    def _cache_key(self, method: str, path: str, params: dict[str, Any] | None) -> str:
        qs = urlencode(sorted((params or {}).items()))
        raw = f"{method}:{path}?{qs}"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
        return f"coc:{digest}"

    async def _emit_usage(self, group: str, status_code: int, cache_hit: bool, latency_ms: int) -> None:
        if self._usage_logger is None:
            return
        try:
            await self._usage_logger(group, status_code, cache_hit, latency_ms)
        except Exception as exc:
            logger.debug("Failed to record API usage telemetry: %s", exc)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        group: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        ttl: int = 0,
        force_refresh: bool = False,
    ) -> CoCResponse:
        if not self.is_configured:
            raise CoCNotConfiguredError("COC_API_TOKEN is not configured", endpoint=path)

        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        cache_key = self._cache_key(method, path, clean_params) if (method == "GET" and ttl > 0) else None
        stale_key = f"stale:{cache_key}" if cache_key else None

        if cache_key and not force_refresh and self._cache is not None:
            cached = await self._cache.get_json(cache_key)
            if cached is not None:
                await self._emit_usage(group, 200, True, 0)
                return CoCResponse(data=cached, from_cache=True)

        client = await self._get_client()
        last_error: CoCApiError | None = None

        for attempt in range(self._max_retries + 1):
            start = time.perf_counter()
            try:
                response = await client.request(method, path, params=clean_params, json=json_body)
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await self._emit_usage(group, 0, False, latency_ms)
                last_error = CoCApiError(f"Network error: {exc}", endpoint=path)
                if attempt < self._max_retries:
                    await asyncio.sleep(min(2**attempt * 0.5, 4.0))
                    continue
                break

            latency_ms = int((time.perf_counter() - start) * 1000)
            status = response.status_code

            if status == 200:
                payload = response.json()
                await self._emit_usage(group, 200, False, latency_ms)
                if cache_key and self._cache is not None:
                    await self._cache.set_json(cache_key, payload, ttl)
                    if stale_key:
                        await self._cache.set_json(stale_key, payload, STALE_CACHE_TTL)
                return CoCResponse(data=payload)

            reason = None
            msg = f"HTTP {status}"
            try:
                err_body = response.json()
                reason = err_body.get("reason")
                msg = err_body.get("message") or reason or msg
            except Exception:
                pass

            await self._emit_usage(group, status, False, latency_ms)

            if status == 404:
                raise CoCNotFoundError(msg, status_code=404, reason=reason, endpoint=path)
            if status == 403:
                raise CoCForbiddenError(msg, status_code=403, reason=reason, endpoint=path)
            if status == 400:
                raise CoCApiError(msg, status_code=400, reason=reason, endpoint=path)
            if status == 429:
                retry_after_raw = response.headers.get("Retry-After")
                retry_after = float(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else 1.5
                last_error = CoCRateLimitError(
                    msg, status_code=429, reason=reason, endpoint=path, retry_after=retry_after
                )
                if attempt < self._max_retries:
                    await asyncio.sleep(min(retry_after, 5.0))
                    continue
                break
            if status == 503:
                last_error = CoCMaintenanceError(msg, status_code=503, reason=reason, endpoint=path)
                break

            last_error = CoCApiError(msg, status_code=status, reason=reason, endpoint=path)
            if status >= 500 and attempt < self._max_retries:
                await asyncio.sleep(min(2**attempt * 0.5, 4.0))
                continue
            break

        # Graceful stale-cache fallback on transient failures / maintenance / rate limits
        if stale_key and self._cache is not None and last_error is not None:
            stale = await self._cache.get_json(stale_key)
            if stale is not None:
                logger.warning("Serving stale cache for %s after %s", path, last_error)
                return CoCResponse(data=stale, from_cache=True, from_stale_cache=True)

        assert last_error is not None
        raise last_error

    # ---------------- Players ----------------

    async def get_player(self, player_tag: str, *, force_refresh: bool = False) -> CoCResponse:
        return await self._request(
            "GET",
            f"/players/{encode_tag(player_tag)}",
            group="players",
            ttl=TTL_PLAYER,
            force_refresh=force_refresh,
        )

    async def verify_player_token(self, player_tag: str, api_token: str) -> CoCResponse:
        """Verify ownership via official one-time in-game API token (never stored)."""
        return await self._request(
            "POST",
            f"/players/{encode_tag(player_tag)}/verifytoken",
            group="verifytoken",
            json_body={"token": api_token.strip()},
            ttl=0,
        )

    # ---------------- Clans & Wars ----------------

    async def search_clans(
        self,
        *,
        name: str | None = None,
        limit: int = 10,
        min_members: int | None = None,
        location_id: int | None = None,
        after: str | None = None,
    ) -> CoCResponse:
        return await self._request(
            "GET",
            "/clans",
            group="clans_search",
            params={
                "name": name,
                "limit": limit,
                "minMembers": min_members,
                "locationId": location_id,
                "after": after,
            },
            ttl=TTL_CLAN,
        )

    async def get_clan(self, clan_tag: str, *, force_refresh: bool = False) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}",
            group="clans",
            ttl=TTL_CLAN,
            force_refresh=force_refresh,
        )

    async def get_clan_members(self, clan_tag: str, *, force_refresh: bool = False) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}/members",
            group="clan_members",
            ttl=TTL_CLAN_MEMBERS,
            force_refresh=force_refresh,
        )

    async def get_current_war(self, clan_tag: str, *, force_refresh: bool = False) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}/currentwar",
            group="current_war",
            ttl=TTL_CURRENT_WAR,
            force_refresh=force_refresh,
        )

    async def get_war_log(self, clan_tag: str, *, limit: int = 10) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}/warlog",
            group="war_log",
            params={"limit": limit},
            ttl=TTL_WAR_LOG,
        )

    async def get_cwl_group(self, clan_tag: str) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}/currentwar/leaguegroup",
            group="cwl_group",
            ttl=TTL_CWL,
        )

    async def get_cwl_war(self, war_tag: str) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clanwarleagues/wars/{encode_tag(war_tag)}",
            group="cwl_war",
            ttl=TTL_CWL,
        )

    async def get_capital_raid_seasons(self, clan_tag: str, *, limit: int = 5) -> CoCResponse:
        return await self._request(
            "GET",
            f"/clans/{encode_tag(clan_tag)}/capitalraidseasons",
            group="capital_raids",
            params={"limit": limit},
            ttl=TTL_CAPITAL_RAIDS,
        )

    # ---------------- Locations & Rankings ----------------

    async def get_locations(self, *, limit: int = 250) -> CoCResponse:
        return await self._request(
            "GET",
            "/locations",
            group="locations",
            params={"limit": limit},
            ttl=TTL_STATIC,
        )

    async def get_player_rankings(self, location_id: str = "global", *, limit: int = 20) -> CoCResponse:
        return await self._request(
            "GET",
            f"/locations/{location_id}/rankings/players",
            group="rankings_players",
            params={"limit": limit},
            ttl=TTL_RANKINGS,
        )

    async def get_clan_rankings(self, location_id: str = "global", *, limit: int = 20) -> CoCResponse:
        return await self._request(
            "GET",
            f"/locations/{location_id}/rankings/clans",
            group="rankings_clans",
            params={"limit": limit},
            ttl=TTL_RANKINGS,
        )

    async def get_builder_player_rankings(self, location_id: str = "global", *, limit: int = 20) -> CoCResponse:
        return await self._request(
            "GET",
            f"/locations/{location_id}/rankings/players-builder-base",
            group="rankings_bb_players",
            params={"limit": limit},
            ttl=TTL_RANKINGS,
        )

    async def get_builder_clan_rankings(self, location_id: str = "global", *, limit: int = 20) -> CoCResponse:
        return await self._request(
            "GET",
            f"/locations/{location_id}/rankings/clans-builder-base",
            group="rankings_bb_clans",
            params={"limit": limit},
            ttl=TTL_RANKINGS,
        )

    async def get_capital_rankings(self, location_id: str = "global", *, limit: int = 20) -> CoCResponse:
        return await self._request(
            "GET",
            f"/locations/{location_id}/rankings/capitals",
            group="rankings_capitals",
            params={"limit": limit},
            ttl=TTL_RANKINGS,
        )

    # ---------------- Metadata / Gold Pass ----------------

    async def get_gold_pass_season(self) -> CoCResponse:
        return await self._request(
            "GET",
            "/goldpass/seasons/current",
            group="gold_pass",
            ttl=TTL_GOLD_PASS,
        )

    async def get_leagues(self) -> CoCResponse:
        return await self._request("GET", "/leagues", group="leagues", ttl=TTL_STATIC)

    async def get_player_labels(self) -> CoCResponse:
        return await self._request("GET", "/labels/players", group="labels", ttl=TTL_STATIC)

    @staticmethod
    def clean_tag(tag: str) -> str:
        return normalize_tag(tag)
