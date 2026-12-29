from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utcnow


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="ar", nullable=False)
    default_location_id: Mapped[str] = mapped_column(String(32), default="global", nullable=False)
    active_player_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    active_clan_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    plan_code: Mapped[str] = mapped_column(String(32), default="free", nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    accounts: Mapped[list["PlayerAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    monitors: Mapped[list["MonitoredTarget"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    goals: Mapped[list["DevelopmentGoal"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class PlayerAccount(Base, TimestampMixin):
    __tablename__ = "player_accounts"
    __table_args__ = (UniqueConstraint("user_id", "player_tag", name="uq_user_player_tag"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    player_tag: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    alias: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cached_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cached_th: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_clan_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cached_clan_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confirmed_creation_date: Mapped[str | None] = mapped_column(String(32), nullable=True)

    user: Mapped["User"] = relationship(back_populates="accounts")


class IndexedPlayer(Base, TimestampMixin):
    """Public player directory for local name search (since official API has no player-name search)."""

    __tablename__ = "indexed_players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_tag: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    name_lower: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    town_hall_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trophies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clan_tag: Mapped[str | None] = mapped_column(String(20), index=True, nullable=True)
    clan_name: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PlayerSnapshot(Base):
    __tablename__ = "player_snapshots"
    __table_args__ = (Index("ix_player_snap_tag_time", "player_tag", "captured_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    town_hall_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exp_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trophies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    best_trophies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    builder_hall_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    builder_trophies: Mapped[int | None] = mapped_column(Integer, nullable=True)
    war_stars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attack_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    defense_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    donations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    donations_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    capital_contributions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clan_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    clan_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    heroes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    troops_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    spells_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    achievement_stars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ClanSnapshot(Base):
    __tablename__ = "clan_snapshots"
    __table_args__ = (Index("ix_clan_snap_tag_time", "clan_tag", "captured_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clan_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    clan_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    clan_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    members_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    war_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    war_win_streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class VillageManualEntry(Base, TimestampMixin):
    """User-entered village stats [USER] unavailable from the official API."""

    __tablename__ = "village_manual_entries"
    __table_args__ = (Index("ix_manual_entry_lookup", "user_id", "player_tag", "category"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    player_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # wall, resource, building, note
    item_name: Mapped[str] = mapped_column(String(120), nullable=False)
    current_value: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    target_value: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    unit: Mapped[str | None] = mapped_column(String(24), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ManualBuilderSlot(Base, TimestampMixin):
    """Manually tracked builder slots [USER] since the official API exposes no timers."""

    __tablename__ = "manual_builder_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    player_tag: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    slot_label: Mapped[str] = mapped_column(String(48), nullable=False)
    task_name: Mapped[str] = mapped_column(String(120), nullable=False)
    finishes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DevelopmentGoal(Base, TimestampMixin):
    __tablename__ = "development_goals"
    __table_args__ = (Index("ix_dev_goal_lookup", "user_id", "player_tag", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    player_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="general", nullable=False)
    # hero, building, wall, resource, troop, spell
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, nullable=False)  # 1=High, 2=Medium, 3=Low
    current_value: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    target_value: Mapped[int] = mapped_column(BigInteger, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)  # active, completed
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="goals")


class DevelopmentPlan(Base, TimestampMixin):
    __tablename__ = "development_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    player_tag: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    plan_type: Mapped[str] = mapped_column(String(16), default="daily", nullable=False)  # daily, weekly
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    remind_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class MonitoredTarget(Base, TimestampMixin):
    __tablename__ = "monitored_targets"
    __table_args__ = (
        UniqueConstraint("user_id", "target_type", "target_tag", name="uq_user_monitor_target"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # player, clan, war, trophies
    target_tag: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_trophy_delta: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    last_state_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="monitors")


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitored_targets.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ServiceCatalogItem(Base, TimestampMixin):
    __tablename__ = "services_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    title_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    title_en: Mapped[str] = mapped_column(String(120), nullable=False)
    description_ar: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description_en: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(12), default="USD", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)


class ServiceOrder(Base, TimestampMixin):
    __tablename__ = "service_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services_catalog.id", ondelete="CASCADE"), index=True
    )
    player_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserSubscription(Base, TimestampMixin):
    __tablename__ = "user_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApiUsageLog(Base):
    __tablename__ = "api_usage_logs"
    __table_args__ = (Index("ix_api_usage_time_status", "created_at", "status_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    endpoint_group: Mapped[str] = mapped_column(String(48), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    error_type: Mapped[str] = mapped_column(String(80), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    user_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, nullable=False
    )


class BroadcastLog(Base):
    __tablename__ = "broadcast_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_preview: Mapped[str] = mapped_column(String(200), nullable=False)
    total_recipients: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    succeeded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIPlayerConfig(Base, TimestampMixin):
    """Per-account autonomous AI management state, strategy, and natural-language directives."""

    __tablename__ = "ai_player_configs"
    __table_args__ = (UniqueConstraint("user_id", "player_tag", name="uq_ai_cfg_user_tag"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    player_tag: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    mode: Mapped[str] = mapped_column(String(16), default="stopped", nullable=False)  # stopped, active, paused
    focus_strategy: Mapped[str] = mapped_column(String(32), default="balanced", nullable=False)
    save_gems: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_instruction: Mapped[str | None] = mapped_column(Text, nullable=True)
    priorities_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    recommended_army: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_daily_report_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIExecutionTask(Base, TimestampMixin):
    """Prioritized AI task queue separating AUTO_VERIFIED actions from BLOCKED_UNSUPPORTED game actions."""

    __tablename__ = "ai_execution_tasks"
    __table_args__ = (
        Index("ix_ai_task_lookup", "user_id", "player_tag", "status"),
        UniqueConstraint("user_id", "player_tag", "task_key", name="uq_ai_task_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    player_tag: Mapped[str] = mapped_column(String(20), nullable=False)
    task_key: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority_score: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(24), default="BLOCKED_UNSUPPORTED", nullable=False
    )  # AUTO_VERIFIED | BLOCKED_UNSUPPORTED
    status: Mapped[str] = mapped_column(
        String(24), default="queued", nullable=False
    )  # queued | in_progress | completed | blocked_unsupported | paused
    verified_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    baseline_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

