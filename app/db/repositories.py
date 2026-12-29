from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import PLAN_LIMITS
from app.core.exceptions import QuotaExceededError
from app.db.models import (
    ApiUsageLog,
    BroadcastLog,
    DevelopmentGoal,
    DevelopmentPlan,
    ErrorLog,
    IndexedPlayer,
    ManualBuilderSlot,
    MonitoredTarget,
    NotificationLog,
    PlayerAccount,
    PlayerSnapshot,
    ServiceCatalogItem,
    ServiceOrder,
    User,
    UserSubscription,
    VillageManualEntry,
)
from app.services.coc_api.models import PlayerSummary


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_plan_limits(plan_code: str) -> dict[str, int]:
    return PLAN_LIMITS.get(plan_code, PLAN_LIMITS["free"])


# ---------------------------------------------------------------------------
# Users & Accounts
# ---------------------------------------------------------------------------

async def get_or_create_user(
    session: AsyncSession,
    telegram_id: int,
    *,
    username: str | None = None,
    full_name: str = "",
    default_language: str = "ar",
    default_location_id: str = "global",
) -> User:
    res = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = res.scalar_one_or_none()
    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            full_name=full_name or "",
            language=default_language,
            default_location_id=default_location_id,
            last_seen_at=_utcnow(),
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user

    user.username = username
    if full_name:
        user.full_name = full_name
    user.last_seen_at = _utcnow()
    await session.commit()
    return user


async def list_user_accounts(session: AsyncSession, user_id: int) -> Sequence[PlayerAccount]:
    res = await session.execute(
        select(PlayerAccount)
        .where(PlayerAccount.user_id == user_id)
        .order_by(desc(PlayerAccount.is_primary), PlayerAccount.created_at)
    )
    return res.scalars().all()


async def add_or_update_account(
    session: AsyncSession,
    user: User,
    summary: PlayerSummary,
    *,
    alias: str | None = None,
    make_active: bool = True,
) -> PlayerAccount:
    res = await session.execute(
        select(PlayerAccount).where(
            PlayerAccount.user_id == user.id,
            PlayerAccount.player_tag == summary.tag,
        )
    )
    acc = res.scalar_one_or_none()
    if acc is None:
        existing_count = await session.scalar(
            select(func.count(PlayerAccount.id)).where(PlayerAccount.user_id == user.id)
        )
        max_accounts = get_plan_limits(user.plan_code)["max_accounts"]
        if (existing_count or 0) >= max_accounts:
            raise QuotaExceededError(f"max_accounts={max_accounts}")

        acc = PlayerAccount(
            user_id=user.id,
            player_tag=summary.tag,
            alias=alias,
            cached_name=summary.name,
            cached_th=summary.town_hall_level,
            cached_clan_tag=summary.clan_tag,
            cached_clan_name=summary.clan_name,
            is_primary=(existing_count or 0) == 0,
        )
        session.add(acc)
    else:
        acc.cached_name = summary.name
        acc.cached_th = summary.town_hall_level
        acc.cached_clan_tag = summary.clan_tag
        acc.cached_clan_name = summary.clan_name
        if alias is not None:
            acc.alias = alias

    if make_active:
        user.active_player_tag = summary.tag
        if summary.clan_tag:
            user.active_clan_tag = summary.clan_tag

    await session.commit()
    await session.refresh(acc)
    return acc


async def switch_active_account(session: AsyncSession, user: User, player_tag: str) -> PlayerAccount | None:
    res = await session.execute(
        select(PlayerAccount).where(
            PlayerAccount.user_id == user.id, PlayerAccount.player_tag == player_tag
        )
    )
    acc = res.scalar_one_or_none()
    if acc is None:
        return None
    await session.execute(
        update(PlayerAccount).where(PlayerAccount.user_id == user.id).values(is_primary=False)
    )
    acc.is_primary = True
    user.active_player_tag = acc.player_tag
    user.active_clan_tag = acc.cached_clan_tag
    await session.commit()
    return acc


async def delete_user_account(session: AsyncSession, user: User, player_tag: str) -> bool:
    res = await session.execute(
        select(PlayerAccount).where(
            PlayerAccount.user_id == user.id, PlayerAccount.player_tag == player_tag
        )
    )
    acc = res.scalar_one_or_none()
    if acc is None:
        return False
    await session.delete(acc)
    await session.flush()

    if user.active_player_tag == player_tag:
        next_res = await session.execute(
            select(PlayerAccount)
            .where(PlayerAccount.user_id == user.id)
            .order_by(PlayerAccount.created_at)
            .limit(1)
        )
        next_acc = next_res.scalar_one_or_none()
        user.active_player_tag = next_acc.player_tag if next_acc else None
        user.active_clan_tag = next_acc.cached_clan_tag if next_acc else None
        if next_acc:
            next_acc.is_primary = True
    await session.commit()
    return True


# ---------------------------------------------------------------------------
# Player Index & Snapshots
# ---------------------------------------------------------------------------

async def upsert_indexed_player(
    session: AsyncSession,
    *,
    tag: str,
    name: str,
    town_hall_level: int | None = None,
    trophies: int = 0,
    clan_tag: str | None = None,
    clan_name: str | None = None,
) -> None:
    res = await session.execute(select(IndexedPlayer).where(IndexedPlayer.player_tag == tag))
    row = res.scalar_one_or_none()
    if row is None:
        row = IndexedPlayer(
            player_tag=tag,
            name=name,
            name_lower=name.lower(),
            town_hall_level=town_hall_level,
            trophies=trophies,
            clan_tag=clan_tag,
            clan_name=clan_name,
        )
        session.add(row)
    else:
        row.name = name
        row.name_lower = name.lower()
        if town_hall_level is not None:
            row.town_hall_level = town_hall_level
        row.trophies = trophies
        row.clan_tag = clan_tag
        row.clan_name = clan_name
    await session.commit()


async def search_indexed_players(
    session: AsyncSession, query: str, *, limit: int = 15
) -> Sequence[IndexedPlayer]:
    needle = f"%{query.strip().lower()}%"
    res = await session.execute(
        select(IndexedPlayer)
        .where(IndexedPlayer.name_lower.like(needle))
        .order_by(desc(IndexedPlayer.trophies), IndexedPlayer.name)
        .limit(limit)
    )
    return res.scalars().all()


async def record_player_snapshot(
    session: AsyncSession, summary: PlayerSummary, *, min_gap_minutes: int = 0
) -> PlayerSnapshot | None:
    if min_gap_minutes > 0:
        latest = await get_latest_snapshot(session, summary.tag)
        if latest and (_utcnow() - latest.captured_at.replace(tzinfo=timezone.utc)) < timedelta(
            minutes=min_gap_minutes
        ):
            return None

    earned_stars, _ = summary.total_achievement_stars
    snap = PlayerSnapshot(
        player_tag=summary.tag,
        name=summary.name,
        town_hall_level=summary.town_hall_level,
        exp_level=summary.exp_level,
        trophies=summary.trophies,
        best_trophies=summary.best_trophies,
        builder_hall_level=summary.builder_hall_level,
        builder_trophies=summary.builder_base_trophies,
        war_stars=summary.war_stars,
        attack_wins=summary.attack_wins,
        defense_wins=summary.defense_wins,
        donations=summary.donations,
        donations_received=summary.donations_received,
        capital_contributions=summary.clan_capital_contributions,
        clan_tag=summary.clan_tag,
        clan_name=summary.clan_name,
        heroes_json=summary.hero_levels_map,
        troops_json=summary.troop_levels_map,
        spells_json=summary.spell_levels_map,
        achievement_stars=earned_stars,
    )
    session.add(snap)
    await session.commit()
    await session.refresh(snap)
    return snap


async def get_latest_snapshot(session: AsyncSession, player_tag: str) -> PlayerSnapshot | None:
    res = await session.execute(
        select(PlayerSnapshot)
        .where(PlayerSnapshot.player_tag == player_tag)
        .order_by(desc(PlayerSnapshot.captured_at))
        .limit(1)
    )
    return res.scalar_one_or_none()


async def get_player_snapshots(
    session: AsyncSession, player_tag: str, *, limit: int = 10
) -> Sequence[PlayerSnapshot]:
    res = await session.execute(
        select(PlayerSnapshot)
        .where(PlayerSnapshot.player_tag == player_tag)
        .order_by(desc(PlayerSnapshot.captured_at))
        .limit(limit)
    )
    return res.scalars().all()


# ---------------------------------------------------------------------------
# Manual Village Entries & Builder Slots
# ---------------------------------------------------------------------------

async def add_manual_entry(
    session: AsyncSession,
    *,
    user_id: int,
    player_tag: str,
    category: str,
    item_name: str,
    current_value: int,
    target_value: int,
    unit: str | None = None,
    notes: str | None = None,
) -> VillageManualEntry:
    entry = VillageManualEntry(
        user_id=user_id,
        player_tag=player_tag,
        category=category,
        item_name=item_name,
        current_value=current_value,
        target_value=target_value,
        unit=unit,
        notes=notes,
    )
    session.add(entry)
    await session.commit()
    await session.refresh(entry)
    return entry


async def list_manual_entries(
    session: AsyncSession, user_id: int, player_tag: str, *, category: str | None = None
) -> Sequence[VillageManualEntry]:
    stmt = select(VillageManualEntry).where(
        VillageManualEntry.user_id == user_id, VillageManualEntry.player_tag == player_tag
    )
    if category:
        stmt = stmt.where(VillageManualEntry.category == category)
    res = await session.execute(stmt.order_by(desc(VillageManualEntry.updated_at)).limit(30))
    return res.scalars().all()


async def add_builder_slot(
    session: AsyncSession,
    *,
    user_id: int,
    player_tag: str,
    slot_label: str,
    task_name: str,
    finishes_at: datetime | None,
) -> ManualBuilderSlot:
    slot = ManualBuilderSlot(
        user_id=user_id,
        player_tag=player_tag,
        slot_label=slot_label,
        task_name=task_name,
        finishes_at=finishes_at,
    )
    session.add(slot)
    await session.commit()
    await session.refresh(slot)
    return slot


async def list_builder_slots(
    session: AsyncSession, user_id: int, player_tag: str
) -> Sequence[ManualBuilderSlot]:
    res = await session.execute(
        select(ManualBuilderSlot)
        .where(ManualBuilderSlot.user_id == user_id, ManualBuilderSlot.player_tag == player_tag)
        .order_by(ManualBuilderSlot.finishes_at.is_(None), ManualBuilderSlot.finishes_at)
    )
    return res.scalars().all()


# ---------------------------------------------------------------------------
# Development Goals & Plans
# ---------------------------------------------------------------------------

async def add_goal(
    session: AsyncSession,
    user: User,
    *,
    player_tag: str,
    category: str,
    title: str,
    priority: int = 2,
    current_value: int = 0,
    target_value: int = 1,
    notes: str | None = None,
) -> DevelopmentGoal:
    cnt = await session.scalar(
        select(func.count(DevelopmentGoal.id)).where(
            DevelopmentGoal.user_id == user.id, DevelopmentGoal.status == "active"
        )
    )
    max_goals = get_plan_limits(user.plan_code)["max_goals"]
    if (cnt or 0) >= max_goals:
        raise QuotaExceededError(f"max_goals={max_goals}")

    goal = DevelopmentGoal(
        user_id=user.id,
        player_tag=player_tag,
        category=category,
        title=title,
        priority=max(1, min(3, priority)),
        current_value=current_value,
        target_value=max(1, target_value),
        notes=notes,
    )
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    return goal


async def list_goals(
    session: AsyncSession, user_id: int, player_tag: str, *, include_completed: bool = True
) -> Sequence[DevelopmentGoal]:
    stmt = select(DevelopmentGoal).where(
        DevelopmentGoal.user_id == user_id, DevelopmentGoal.player_tag == player_tag
    )
    if not include_completed:
        stmt = stmt.where(DevelopmentGoal.status == "active")
    res = await session.execute(
        stmt.order_by(DevelopmentGoal.status, DevelopmentGoal.priority, desc(DevelopmentGoal.created_at))
    )
    return res.scalars().all()


async def complete_goal(session: AsyncSession, user_id: int, goal_id: int) -> bool:
    res = await session.execute(
        select(DevelopmentGoal).where(DevelopmentGoal.id == goal_id, DevelopmentGoal.user_id == user_id)
    )
    goal = res.scalar_one_or_none()
    if not goal:
        return False
    goal.status = "completed"
    goal.current_value = goal.target_value
    await session.commit()
    return True


async def delete_goal(session: AsyncSession, user_id: int, goal_id: int) -> bool:
    res = await session.execute(
        select(DevelopmentGoal).where(DevelopmentGoal.id == goal_id, DevelopmentGoal.user_id == user_id)
    )
    goal = res.scalar_one_or_none()
    if not goal:
        return False
    await session.delete(goal)
    await session.commit()
    return True


async def add_plan_item(
    session: AsyncSession,
    *,
    user_id: int,
    player_tag: str,
    plan_type: str,
    title: str,
    remind_at: datetime | None = None,
) -> DevelopmentPlan:
    item = DevelopmentPlan(
        user_id=user_id,
        player_tag=player_tag,
        plan_type=plan_type,
        title=title,
        remind_at=remind_at,
    )
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item


async def list_plan_items(
    session: AsyncSession, user_id: int, player_tag: str, plan_type: str
) -> Sequence[DevelopmentPlan]:
    res = await session.execute(
        select(DevelopmentPlan)
        .where(
            DevelopmentPlan.user_id == user_id,
            DevelopmentPlan.player_tag == player_tag,
            DevelopmentPlan.plan_type == plan_type,
        )
        .order_by(DevelopmentPlan.is_completed, desc(DevelopmentPlan.created_at))
        .limit(25)
    )
    return res.scalars().all()


async def toggle_plan_item(session: AsyncSession, user_id: int, item_id: int) -> bool:
    res = await session.execute(
        select(DevelopmentPlan).where(DevelopmentPlan.id == item_id, DevelopmentPlan.user_id == user_id)
    )
    item = res.scalar_one_or_none()
    if not item:
        return False
    item.is_completed = not item.is_completed
    await session.commit()
    return True


# ---------------------------------------------------------------------------
# Monitoring & Notifications
# ---------------------------------------------------------------------------

async def add_or_update_monitor(
    session: AsyncSession,
    user: User,
    *,
    target_type: str,
    target_tag: str,
    label: str | None = None,
    interval_minutes: int = 30,
    notify_on_trophy_delta: int = 50,
) -> MonitoredTarget:
    limits = get_plan_limits(user.plan_code)
    effective_interval = max(interval_minutes, limits["min_interval_min"])

    res = await session.execute(
        select(MonitoredTarget).where(
            MonitoredTarget.user_id == user.id,
            MonitoredTarget.target_type == target_type,
            MonitoredTarget.target_tag == target_tag,
        )
    )
    mon = res.scalar_one_or_none()
    if mon is None:
        cnt = await session.scalar(
            select(func.count(MonitoredTarget.id)).where(MonitoredTarget.user_id == user.id)
        )
        if (cnt or 0) >= limits["max_monitors"]:
            raise QuotaExceededError(f"max_monitors={limits['max_monitors']}")
        mon = MonitoredTarget(
            user_id=user.id,
            target_type=target_type,
            target_tag=target_tag,
            label=label,
            interval_minutes=effective_interval,
            notify_on_trophy_delta=notify_on_trophy_delta,
        )
        session.add(mon)
    else:
        mon.is_active = True
        mon.interval_minutes = effective_interval
        if label:
            mon.label = label
        mon.notify_on_trophy_delta = notify_on_trophy_delta

    await session.commit()
    await session.refresh(mon)
    return mon


async def list_user_monitors(session: AsyncSession, user_id: int) -> Sequence[MonitoredTarget]:
    res = await session.execute(
        select(MonitoredTarget)
        .where(MonitoredTarget.user_id == user_id)
        .order_by(desc(MonitoredTarget.is_active), MonitoredTarget.created_at)
    )
    return res.scalars().all()


async def toggle_monitor(session: AsyncSession, user_id: int, monitor_id: int) -> MonitoredTarget | None:
    res = await session.execute(
        select(MonitoredTarget).where(MonitoredTarget.id == monitor_id, MonitoredTarget.user_id == user_id)
    )
    mon = res.scalar_one_or_none()
    if not mon:
        return None
    mon.is_active = not mon.is_active
    await session.commit()
    return mon


async def delete_monitor(session: AsyncSession, user_id: int, monitor_id: int) -> bool:
    res = await session.execute(
        select(MonitoredTarget).where(MonitoredTarget.id == monitor_id, MonitoredTarget.user_id == user_id)
    )
    mon = res.scalar_one_or_none()
    if not mon:
        return False
    await session.delete(mon)
    await session.commit()
    return True


async def log_notification(
    session: AsyncSession,
    *,
    user_id: int,
    event_type: str,
    summary: str,
    monitor_id: int | None = None,
) -> None:
    session.add(
        NotificationLog(
            user_id=user_id, monitor_id=monitor_id, event_type=event_type, summary=summary
        )
    )
    await session.commit()


# ---------------------------------------------------------------------------
# Store & Subscriptions
# ---------------------------------------------------------------------------

async def ensure_default_services(session: AsyncSession) -> None:
    cnt = await session.scalar(select(func.count(ServiceCatalogItem.id)))
    if (cnt or 0) > 0:
        return
    defaults = [
        ServiceCatalogItem(
            code="plan_pro",
            title_ar="باقة برو (Pro)",
            title_en="Pro Plan",
            description_ar="حتى 15 حساباً، 20 هدف مراقبة، فحص كل 5 دقائق، وتقارير تطوير متقدمة.",
            description_en="Up to 15 accounts, 20 monitors, 5-min checks, and advanced planning.",
            price=4.99,
            currency="USD",
            sort_order=10,
        ),
        ServiceCatalogItem(
            code="plan_clan_leader",
            title_ar="باقة قائد الكلان",
            title_en="Clan Leader Plan",
            description_ar="إدارة شاملة للكلان، 25 حساباً، 40 مراقبة حروب وأعضاء، وتنبيهات مخصصة.",
            description_en="Full clan analytics, 25 accounts, 40 war & member monitors, custom alerts.",
            price=9.99,
            currency="USD",
            sort_order=20,
        ),
        ServiceCatalogItem(
            code="custom_analysis",
            title_ar="تقرير تحليل كلان مخصص",
            title_en="Custom Clan Audit Report",
            description_ar="مراجعة كاملة للأداء في الحروب والعاصمة والتبرعات مع خطة تطوير أسبوعية.",
            description_en="Complete war, capital, and donation audit with a weekly improvement plan.",
            price=14.99,
            currency="USD",
            sort_order=30,
        ),
    ]
    session.add_all(defaults)
    await session.commit()


async def list_services(session: AsyncSession, *, active_only: bool = True) -> Sequence[ServiceCatalogItem]:
    stmt = select(ServiceCatalogItem)
    if active_only:
        stmt = stmt.where(ServiceCatalogItem.is_active.is_(True))
    res = await session.execute(stmt.order_by(ServiceCatalogItem.sort_order, ServiceCatalogItem.id))
    return res.scalars().all()


async def create_service_order(
    session: AsyncSession, *, user_id: int, service_id: int, player_tag: str | None, notes: str | None = None
) -> ServiceOrder:
    order = ServiceOrder(user_id=user_id, service_id=service_id, player_tag=player_tag, notes=notes)
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return order


# ---------------------------------------------------------------------------
# Telemetry, Error Logs & Admin
# ---------------------------------------------------------------------------

async def log_api_usage(
    session: AsyncSession,
    endpoint_group: str,
    status_code: int,
    cache_hit: bool,
    latency_ms: int,
) -> None:
    session.add(
        ApiUsageLog(
            endpoint_group=endpoint_group,
            status_code=status_code,
            cache_hit=cache_hit,
            latency_ms=latency_ms,
        )
    )
    await session.commit()


async def log_error(
    session: AsyncSession,
    *,
    source: str,
    error_type: str,
    message: str,
    user_telegram_id: int | None = None,
) -> None:
    session.add(
        ErrorLog(
            source=source,
            error_type=error_type,
            message=message[:2000],
            user_telegram_id=user_telegram_id,
        )
    )
    await session.commit()


async def get_admin_overview_stats(session: AsyncSession) -> dict[str, int | float]:
    now = _utcnow()
    day_ago = now - timedelta(hours=24)

    users_total = await session.scalar(select(func.count(User.id))) or 0
    users_active_24h = (
        await session.scalar(select(func.count(User.id)).where(User.last_seen_at >= day_ago)) or 0
    )
    accounts_total = await session.scalar(select(func.count(PlayerAccount.id))) or 0
    monitors_active = (
        await session.scalar(
            select(func.count(MonitoredTarget.id)).where(MonitoredTarget.is_active.is_(True))
        )
        or 0
    )
    indexed_players = await session.scalar(select(func.count(IndexedPlayer.id))) or 0
    orders_pending = (
        await session.scalar(
            select(func.count(ServiceOrder.id)).where(ServiceOrder.status == "pending")
        )
        or 0
    )
    api_24h = (
        await session.scalar(select(func.count(ApiUsageLog.id)).where(ApiUsageLog.created_at >= day_ago))
        or 0
    )
    api_cache_24h = (
        await session.scalar(
            select(func.count(ApiUsageLog.id)).where(
                ApiUsageLog.created_at >= day_ago, ApiUsageLog.cache_hit.is_(True)
            )
        )
        or 0
    )
    errors_24h = (
        await session.scalar(select(func.count(ErrorLog.id)).where(ErrorLog.created_at >= day_ago))
        or 0
    )

    hit_rate = round((api_cache_24h / api_24h) * 100, 1) if api_24h else 0.0
    return {
        "users_total": users_total,
        "users_active_24h": users_active_24h,
        "accounts_total": accounts_total,
        "monitors_active": monitors_active,
        "indexed_players": indexed_players,
        "orders_pending": orders_pending,
        "api_24h": api_24h,
        "api_cache_hit_rate": hit_rate,
        "errors_24h": errors_24h,
    }


async def record_broadcast_log(
    session: AsyncSession,
    *,
    admin_telegram_id: int,
    message_preview: str,
    total_recipients: int,
    succeeded: int,
    failed: int,
) -> None:
    session.add(
        BroadcastLog(
            admin_telegram_id=admin_telegram_id,
            message_preview=message_preview[:190],
            total_recipients=total_recipients,
            succeeded=succeeded,
            failed=failed,
        )
    )
    await session.commit()


async def assign_subscription(
    session: AsyncSession, target_telegram_id: int, plan_code: str, days: int | None = 30
) -> User | None:
    res = await session.execute(select(User).where(User.telegram_id == target_telegram_id))
    user = res.scalar_one_or_none()
    if user is None:
        return None
    user.plan_code = plan_code
    expires_at = (_utcnow() + timedelta(days=days)) if days else None
    session.add(UserSubscription(user_id=user.id, plan_code=plan_code, expires_at=expires_at))
    await session.commit()
    return user
