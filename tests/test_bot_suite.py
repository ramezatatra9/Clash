from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from app.bot.dispatcher import create_dispatcher
from app.bot.formatters import (
    format_account_age,
    format_achievements,
    format_builder_base,
    format_capital_raids,
    format_clan_leader_dashboard,
    format_comparison,
    format_current_war,
    format_diff_report,
    format_heroes_and_army,
    format_player_profile,
    format_rankings,
    format_war_log,
)
from app.bot.keyboards import main_menu_kb
from app.cache.redis_client import CacheManager
from app.config import Settings
from app.core.exceptions import (
    CoCForbiddenError,
    CoCNotConfiguredError,
    CoCNotFoundError,
    InvalidTagError,
)
from app.core.security import encode_tag, esc, mask_secret, normalize_tag
from app.db.repositories import (
    add_builder_slot,
    add_goal,
    add_manual_entry,
    add_or_update_account,
    add_or_update_monitor,
    add_plan_item,
    assign_subscription,
    complete_goal,
    create_service_order,
    delete_user_account,
    ensure_default_services,
    get_admin_overview_stats,
    get_or_create_user,
    get_player_snapshots,
    list_goals,
    list_plan_items,
    list_services,
    list_user_accounts,
    record_player_snapshot,
    search_indexed_players,
    switch_active_account,
    toggle_plan_item,
    upsert_indexed_player,
)
from app.db.session import Database
from app.i18n.ar import MESSAGES_AR
from app.i18n.en import MESSAGES_EN
from app.scheduler.jobs import run_builder_reminders, run_monitoring_cycle
from app.services.analytics import (
    compute_snapshot_diff,
    estimate_account_age,
    progress_bar,
    summarize_village_export_json,
)
from app.services.coc_api.client import CoCApiClient
from app.services.coc_api.models import PlayerSummary


def sample_player_payload(tag: str = "#2PP", name: str = "Chief <Pro>", th: int = 16, trophies: int = 5200) -> dict[str, Any]:
    return {
        "tag": tag,
        "name": name,
        "townHallLevel": th,
        "townHallWeaponLevel": 5,
        "expLevel": 225,
        "trophies": trophies,
        "bestTrophies": 5600,
        "warStars": 1450,
        "attackWins": 80,
        "defenseWins": 12,
        "builderHallLevel": 10,
        "builderBaseTrophies": 4100,
        "bestBuilderBaseTrophies": 4500,
        "donations": 3400,
        "donationsReceived": 2100,
        "clanCapitalContributions": 1250000,
        "clan": {"tag": "#CLAN1", "name": "Falcons", "clanLevel": 20},
        "leagueTier": {"id": 105000000, "name": "Legend League"},
        "builderBaseLeague": {"id": 44000035, "name": "Platinum I"},
        "heroes": [
            {"name": "Barbarian King", "level": 92, "maxLevel": 95, "village": "home"},
            {"name": "Archer Queen", "level": 95, "maxLevel": 95, "village": "home"},
            {"name": "Battle Machine", "level": 35, "maxLevel": 35, "village": "builderBase"},
        ],
        "heroEquipment": [
            {"name": "Giant Gauntlet", "level": 24, "maxLevel": 27, "village": "home"},
        ],
        "troops": [
            {"name": "Electro Dragon", "level": 7, "maxLevel": 7, "village": "home"},
            {"name": "Baby Dragon", "level": 18, "maxLevel": 20, "village": "builderBase"},
        ],
        "spells": [
            {"name": "Rage Spell", "level": 6, "maxLevel": 6, "village": "home"},
        ],
        "achievements": [
            {"name": "Nice and Tidy", "stars": 3, "value": 4200, "target": 500, "info": "Clear obstacles"},
            {"name": "Friend in Need", "stars": 3, "value": 90000, "target": 25000, "info": "Donate troops"},
        ],
    }


def test_security_and_tags() -> None:
    assert normalize_tag("2pp") == "#2PP"
    assert normalize_tag("#o89py") == "#089PY"
    assert encode_tag("#2PP") == "%232PP"
    assert esc("<script>&") == "&lt;script&gt;&amp;"
    assert mask_secret("123456789:ABCDEF") == "123***DEF"
    with pytest.raises(InvalidTagError):
        normalize_tag("#")
    with pytest.raises(InvalidTagError):
        normalize_tag("#INVALID_CHAR!")


def test_i18n_parity() -> None:
    assert set(MESSAGES_AR.keys()) == set(MESSAGES_EN.keys())
    for k in MESSAGES_AR:
        assert MESSAGES_AR[k].strip()
        assert MESSAGES_EN[k].strip()


def test_main_menu_has_all_18_sections_and_admin_toggle() -> None:
    kb_user = main_menu_kb("ar", is_admin=False)
    callbacks_user = [btn.callback_data for row in kb_user.inline_keyboard for btn in row]
    expected_sections = [
        "acc:menu", "lead:menu", "player:menu", "mon:menu",
        "rank:players", "rank:clans", "bb:menu", "vil:menu",
        "age:menu", "cmp:menu", "prog:menu", "army:menu",
        "ach:menu", "war:current", "war:log", "cap:menu",
        "search:menu", "store:menu", "dev:menu", "settings:lang", "settings:menu",
    ]
    for cb in expected_sections:
        assert cb in callbacks_user
    assert "admin:menu" not in callbacks_user

    kb_admin = main_menu_kb("en", is_admin=True)
    callbacks_admin = [btn.callback_data for row in kb_admin.inline_keyboard for btn in row]
    assert "admin:menu" in callbacks_admin


def test_formatters_and_analytics_badges() -> None:
    p1 = PlayerSummary.from_api(sample_player_payload("#2PP", "Alpha", 16, 5200))
    p2 = PlayerSummary.from_api(sample_player_payload("#9QQ", "Beta", 15, 4900))
    assert "[API]" in format_player_profile(p1, "ar")
    assert "[API]" in format_player_profile(p1, "en")
    assert "Giant Gauntlet" in format_heroes_and_army(p1, "ar")
    assert "Battle Machine" in format_builder_base(p1, "en")
    assert "Nice and Tidy" in format_achievements(p1, "ar")
    est = estimate_account_age(p1, first_seen_at=datetime.now(timezone.utc) - timedelta(days=100), lang="ar")
    assert "[EST]" in format_account_age(p1, est, lang="ar")
    assert "Alpha" in format_comparison(p1, p2, "ar")
    assert "Falcons" in format_clan_leader_dashboard(
        {"name": "Falcons", "tag": "#CLAN1", "clanLevel": 20, "isWarLogPublic": True},
        [{"name": "Alpha", "donations": 100, "donationsReceived": 20}],
        "ar",
    )
    assert "Battle Day" in format_current_war(
        {"state": "inWar", "teamSize": 15, "clan": {"name": "A", "stars": 20}, "opponent": {"name": "B", "stars": 15}},
        "en",
    )
    assert "Falcons" in format_war_log(
        [{"result": "win", "teamSize": 15, "clan": {"stars": 40, "destructionPercentage": 98.5}, "opponent": {"name": "Falcons"}}],
        "#CLAN1",
        "ar",
    )
    assert "1,500" in format_capital_raids(
        [{"capitalTotalLoot": 500000, "totalAttacks": 40, "members": [{"name": "A", "capitalResourcesLooted": 1500, "attacks": 5, "attackLimit": 5, "bonusAttackLimit": 1}]}],
        "#CLAN1",
        "en",
    )
    assert "Legend" not in format_rankings([{"rank": 1, "name": "Top1", "tag": "#AAA", "trophies": 6000}], "players", "global", "en")
    assert "Top1" in format_rankings([{"rank": 1, "name": "Top1", "tag": "#AAA", "trophies": 6000}], "players", "global", "en")
    assert progress_bar(5, 10, 10) == "█████░░░░░ 50%"

    export = summarize_village_export_json(
        {"tag": "#2PP", "buildings": [{"cnt": 5}, {"cnt": 3}], "traps": [{"cnt": 4}], "heroes": [{"cnt": 1}]}
    )
    assert export["buildings"] == 8
    assert export["traps"] == 4


@pytest.mark.asyncio
async def test_coc_api_client_caching_and_stale_fallback() -> None:
    calls = {"count": 0, "mode": "ok"}

    async def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if request.url.path.endswith("/verifytoken"):
            return httpx.Response(200, json={"tag": "#2PP", "status": "ok"})
        if calls["mode"] == "ok":
            return httpx.Response(200, json=sample_player_payload("#2PP", "CachedHero"))
        if calls["mode"] == "503":
            return httpx.Response(503, json={"reason": "inMaintenance"})
        if calls["mode"] == "404":
            return httpx.Response(404, json={"reason": "notFound"})
        return httpx.Response(403, json={"reason": "accessDenied"})

    cache = CacheManager("redis://localhost:6399/0")  # Uses safe in-memory backup without Redis
    client = CoCApiClient(
        token="test-token",
        cache=cache,
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )

    try:
        # 1st fetch hits transport
        r1 = await client.get_player("#2PP")
        assert r1.from_cache is False
        assert calls["count"] == 1

        # 2nd fetch hits cache
        r2 = await client.get_player("#2PP")
        assert r2.from_cache is True
        assert calls["count"] == 1

        # Maintenance with force_refresh serves stale cache fallback
        calls["mode"] = "503"
        r3 = await client.get_player("#2PP", force_refresh=True)
        assert r3.from_stale_cache is True

        # 404 and 403 surface typed exceptions
        calls["mode"] = "404"
        with pytest.raises(CoCNotFoundError):
            await client.get_player("#9999")
        calls["mode"] = "403"
        with pytest.raises(CoCForbiddenError):
            await client.get_war_log("#9999")

        # verifytoken never cached
        v = await client.verify_player_token("#2PP", "one-time-token")
        assert v.data["status"] == "ok"

        unconfigured = CoCApiClient(token="YOUR_CLASH_OF_CLANS_API_TOKEN_HERE")
        with pytest.raises(CoCNotConfiguredError):
            await unconfigured.get_player("#2PP")
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_database_services_and_scheduler_end_to_end() -> None:
    db = Database("sqlite+aiosqlite:///:memory:")
    await db.create_tables()

    try:
        async with db.session() as session:
            user = await get_or_create_user(session, 123456, username="chief", full_name="Chief")
            assert user.language == "ar"

            p1 = PlayerSummary.from_api(sample_player_payload("#2PP", "MainOne", 16, 5100))
            p2 = PlayerSummary.from_api(sample_player_payload("#9QQ", "MiniTwo", 13, 3900))
            await add_or_update_account(session, user, p1)
            await add_or_update_account(session, user, p2)
            accs = await list_user_accounts(session, user.id)
            assert len(accs) == 2

            await switch_active_account(session, user, "#2PP")
            assert user.active_player_tag == "#2PP"

            # Search index
            await upsert_indexed_player(session, tag="#2PP", name="MainOne", town_hall_level=16, trophies=5100)
            matches = await search_indexed_players(session, "main")
            assert len(matches) == 1

            # Snapshot diff
            snap = await record_player_snapshot(session, p1)
            assert snap is not None
            p1_later_raw = sample_player_payload("#2PP", "MainOne", 16, 5260)
            p1_later_raw["heroes"][0]["level"] = 94
            p1_later = PlayerSummary.from_api(p1_later_raw)
            diff = compute_snapshot_diff(snap, p1_later)
            assert diff["trophies_delta"] == 160
            assert ("Barbarian King", 92, 94) in diff["hero_changes"]
            assert "+160" in format_diff_report(p1_later, diff, "ar")
            assert len(await get_player_snapshots(session, "#2PP")) == 1

            # Manual village entries & builder slots
            await add_manual_entry(
                session, user_id=user.id, player_tag="#2PP", category="wall",
                item_name="Walls Lv16", current_value=120, target_value=325,
            )
            await add_builder_slot(
                session, user_id=user.id, player_tag="#2PP", slot_label="Builder 1",
                task_name="Eagle Artillery", finishes_at=datetime.now(timezone.utc) - timedelta(minutes=5),
            )

            # Dev goals & plans
            g = await add_goal(
                session, user, player_tag="#2PP", category="hero", title="Queen 95",
                priority=1, current_value=90, target_value=95,
            )
            assert len(await list_goals(session, user.id, "#2PP")) == 1
            assert await complete_goal(session, user.id, g.id) is True

            item = await add_plan_item(session, user_id=user.id, player_tag="#2PP", plan_type="daily", title="8 Legend Attacks")
            assert await toggle_plan_item(session, user.id, item.id) is True
            assert (await list_plan_items(session, user.id, "#2PP", "daily"))[0].is_completed is True

            # Store & Admin stats & subscription
            await ensure_default_services(session)
            svcs = await list_services(session)
            assert len(svcs) >= 3
            await create_service_order(session, user_id=user.id, service_id=svcs[0].id, player_tag="#2PP")
            await assign_subscription(session, 123456, "pro", 30)
            stats = await get_admin_overview_stats(session)
            assert stats["users_total"] == 1
            assert stats["orders_pending"] == 1

            # Monitoring + Quota sanity
            await add_or_update_monitor(session, user, target_type="player", target_tag="#2PP", interval_minutes=1)
            await delete_user_account(session, user, "#9QQ")
            assert len(await list_user_accounts(session, user.id)) == 1

        # Test scheduler jobs against mock CoC API
        step = {"trophies": 5100}

        async def mock_coc(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=sample_player_payload("#2PP", "MainOne", 16, step["trophies"]))

        coc = CoCApiClient(token="tok", transport=httpx.MockTransport(mock_coc))
        try:
            # First run primes baseline state (no alert)
            assert await run_monitoring_cycle(None, db, coc) == 0

            # Force monitor due again with large trophy jump
            from sqlalchemy import update
            from app.db.models import MonitoredTarget
            async with db.session() as session:
                await session.execute(
                    update(MonitoredTarget).values(last_checked_at=datetime.now(timezone.utc) - timedelta(hours=1))
                )
                await session.commit()
            step["trophies"] = 5220
            assert await run_monitoring_cycle(None, db, coc) == 1
        finally:
            await coc.close()

        # Builder reminder fires once for past-due slot
        assert await run_builder_reminders(None, db) == 1
        assert await run_builder_reminders(None, db) == 0

        # Ensure Dispatcher wires all routers cleanly (including ai_auto last)
        settings = Settings(bot_token="123:abc", admin_ids=[123456])
        cache = CacheManager("redis://localhost:6399/0")
        dp = create_dispatcher(settings=settings, db=db, cache=cache, coc=CoCApiClient(token="tok"))
        assert len(dp.sub_routers) == 11
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_ai_manager_nl_parser_and_api_verification() -> None:
    from app.scheduler.jobs import run_ai_management_cycle
    from app.services.ai_manager import (
        apply_nl_instruction,
        format_ai_daily_report,
        format_ai_priorities,
        format_ai_status_report,
        get_or_create_ai_config,
        list_ai_tasks,
        parse_instruction,
    )

    # Bilingual natural-language directive parsing
    d1 = parse_instruction("Focus on farming and upgrading defenses. Save gems.")
    assert d1.focus_strategy == "farming_defenses"
    assert d1.save_gems is True
    assert d1.priorities_delta["farming"] >= 90
    assert d1.priorities_delta["defenses"] >= 90

    d2 = parse_instruction("ركز على تطوير الجيش وجهز استراتيجية هجوم")
    assert d2.focus_strategy == "army_offense"
    assert d2.request_attack_strategy is True

    d3 = parse_instruction("بدي البوت يلعب تلقائياً دون تدخل بشري وتطوير الجدران")
    assert d3.request_gameplay_automation is True
    assert d3.priorities_delta["walls"] >= 90

    db = Database("sqlite+aiosqlite:///:memory:")
    await db.create_tables()
    try:
        async with db.session() as session:
            user = await get_or_create_user(session, 999111, username="auto_user")
            cfg = await get_or_create_ai_config(session, user.id, "#2PP")
            cfg.mode = "active"
            await session.commit()

            p_initial = PlayerSummary.from_api(sample_player_payload("#2PP", "AIHero", 16, 5100))
            parsed, tasks = await apply_nl_instruction(
                session, cfg, "Prioritize heroes and prepare an attack strategy", p_initial, lang="ar"
            )
            assert parsed.request_attack_strategy is True
            # Ensure gameplay tasks are honestly BLOCKED_UNSUPPORTED (never faked!)
            blocked = [t for t in tasks if t.execution_mode == "BLOCKED_UNSUPPORTED"]
            auto_done = [t for t in tasks if t.execution_mode == "AUTO_VERIFIED" and t.status == "completed"]
            assert len(blocked) >= 4
            assert all(t.status == "blocked_unsupported" for t in blocked)
            assert len(auto_done) >= 2

            status_txt = await format_ai_status_report(session, cfg, "ar")
            assert "BLOCKED" in status_txt or "محظورة" in status_txt
            prio_txt = format_ai_priorities(cfg, tasks, "en")
            assert "BLOCKED_UNSUPPORTED" in prio_txt
            daily_txt = format_ai_daily_report(cfg, tasks, "en")
            assert "Completed & Verified" in daily_txt
            assert "Blocked In-Game Actions" in daily_txt

            # Now simulate REAL upgrade detected in official [API] snapshot (King 92 -> 93)
            p_upgraded_raw = sample_player_payload("#2PP", "AIHero", 16, 5150)
            p_upgraded_raw["heroes"][0]["level"] = 93

            async def mock_coc(request: httpx.Request) -> httpx.Response:
                return httpx.Response(200, json=p_upgraded_raw)

            coc = CoCApiClient(token="tok", transport=httpx.MockTransport(mock_coc))
            try:
                assert await run_ai_management_cycle(None, db, coc) == 1
            finally:
                await coc.close()

        async with db.session() as verify_session:
            updated_tasks = await list_ai_tasks(verify_session, user.id, "#2PP")
            king_done = next(
                t for t in updated_tasks if t.target_name == "Barbarian King" and t.baseline_level == 92
            )
            king_next = next(
                t for t in updated_tasks if t.target_name == "Barbarian King" and t.baseline_level == 93
            )
            assert king_done.status == "completed"
            assert king_done.verified_by == "api_snapshot"
            assert king_next.status == "blocked_unsupported"
    finally:
        await db.close()
