from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.core.security import esc
from app.db.models import AIPlayerConfig, ManualBuilderSlot, MonitoredTarget, User
from app.db.repositories import log_notification, record_player_snapshot
from app.db.session import Database
from app.services.ai_manager import (
    evaluate_village_and_build_queue,
    format_ai_daily_report,
)
from app.services.coc_api import CoCApiClient
from app.services.coc_api.models import PlayerSummary

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def run_monitoring_cycle(bot: Bot | None, db: Database, coc: CoCApiClient) -> int:
    """Check due MonitoredTarget records and emit change alerts."""
    if not coc.is_configured:
        return 0

    now = _utcnow()
    alerts_sent = 0

    async with db.session() as session:
        res = await session.execute(
            select(MonitoredTarget)
            .options(selectinload(MonitoredTarget.user))
            .where(MonitoredTarget.is_active.is_(True))
        )
        monitors = res.scalars().all()

        for mon in monitors:
            user = mon.user
            if user is None or user.is_banned or not user.notifications_enabled:
                continue
            if mon.last_checked_at is not None:
                elapsed = now - _as_utc(mon.last_checked_at)
                if elapsed < timedelta(minutes=max(1, mon.interval_minutes)):
                    continue

            try:
                alert_text = await _check_single_monitor(session, mon, user, coc)
                mon.last_checked_at = now
                await session.commit()

                if alert_text:
                    if bot is not None:
                        try:
                            await bot.send_message(user.telegram_id, alert_text)
                        except Exception as send_exc:
                            logger.warning("Failed sending monitor alert to %s: %s", user.telegram_id, send_exc)
                    await log_notification(
                        session,
                        user_id=user.id,
                        monitor_id=mon.id,
                        event_type=f"monitor:{mon.target_type}",
                        summary=alert_text[:500],
                    )
                    alerts_sent += 1
            except Exception as exc:
                logger.warning("Monitor check failed (%s %s): %s", mon.target_type, mon.target_tag, exc)

    return alerts_sent


async def _check_single_monitor(
    session, mon: MonitoredTarget, user: User, coc: CoCApiClient
) -> str | None:
    prev = dict(mon.last_state_json or {})
    lang = user.language

    if mon.target_type in {"player", "trophies"}:
        resp = await coc.get_player(mon.target_tag, force_refresh=True)
        p = PlayerSummary.from_api(resp.data)
        await record_player_snapshot(session, p, min_gap_minutes=60)
        new_state = {
            "name": p.name,
            "th": p.town_hall_level,
            "trophies": p.trophies,
            "war_stars": p.war_stars,
            "clan_tag": p.clan_tag,
        }
        mon.last_state_json = new_state
        if not prev:
            return None

        changes: list[str] = []
        if p.town_hall_level != prev.get("th"):
            changes.append(
                f"🏰 TH: {prev.get('th')} → {p.town_hall_level}"
            )
        delta_t = p.trophies - int(prev.get("trophies", p.trophies))
        if abs(delta_t) >= mon.notify_on_trophy_delta:
            sign = "+" if delta_t > 0 else ""
            changes.append(f"🏆 {'الكؤوس' if lang == 'ar' else 'Trophies'}: {prev.get('trophies')} → {p.trophies} ({sign}{delta_t})")
        if mon.target_type == "player" and p.clan_tag != prev.get("clan_tag"):
            changes.append(
                f"🛡️ {'تغير الكلان' if lang == 'ar' else 'Clan changed'}: {esc(p.clan_name or 'None')}"
            )
        if not changes:
            return None
        title = "🔔 <b>تنبيه مراقبة لاعب</b>" if lang == "ar" else "🔔 <b>Player Monitor Alert</b>"
        return f"{title}\n{esc(p.name)} (<code>{esc(p.tag)}</code>)\n" + "\n".join(changes)

    if mon.target_type == "war":
        resp = await coc.get_current_war(mon.target_tag, force_refresh=True)
        state = resp.data.get("state", "unknown")
        opp = (resp.data.get("opponent") or {}).get("name", "")
        mon.last_state_json = {"state": state, "opponent": opp}
        if not prev or prev.get("state") == state:
            return None
        title = "⚔️ <b>تغير حالة الحرب</b>" if lang == "ar" else "⚔️ <b>War State Change</b>"
        return (
            f"{title}\n<code>{esc(mon.target_tag)}</code>\n"
            f"{esc(prev.get('state'))} → <b>{esc(state)}</b>"
            + (f"\n🆚 {esc(opp)}" if opp else "")
        )

    if mon.target_type == "clan":
        resp = await coc.get_clan(mon.target_tag, force_refresh=True)
        clan = resp.data
        new_state = {
            "name": clan.get("name"),
            "level": clan.get("clanLevel"),
            "members": clan.get("members"),
            "war_wins": clan.get("warWins"),
        }
        mon.last_state_json = new_state
        if not prev:
            return None
        changes = []
        if new_state["level"] != prev.get("level"):
            changes.append(f"⭐ Level: {prev.get('level')} → {new_state['level']}")
        if new_state["members"] != prev.get("members"):
            changes.append(f"👥 Members: {prev.get('members')} → {new_state['members']}")
        if new_state["war_wins"] != prev.get("war_wins"):
            changes.append(f"⚔️ War Wins: {prev.get('war_wins')} → {new_state['war_wins']}")
        if not changes:
            return None
        title = "🏰 <b>تنبيه مراقبة كلان</b>" if lang == "ar" else "🏰 <b>Clan Monitor Alert</b>"
        return f"{title}\n{esc(new_state['name'])} (<code>{esc(mon.target_tag)}</code>)\n" + "\n".join(changes)

    return None


async def run_builder_reminders(bot: Bot | None, db: Database) -> int:
    """Notify users when a manually logged builder slot [USER] finishes."""
    now = _utcnow()
    sent = 0
    async with db.session() as session:
        res = await session.execute(
            select(ManualBuilderSlot).where(
                ManualBuilderSlot.reminder_sent.is_(False),
                ManualBuilderSlot.finishes_at.is_not(None),
                ManualBuilderSlot.finishes_at <= now,
            )
        )
        slots = res.scalars().all()
        for slot in slots:
            user = await session.scalar(select(User).where(User.id == slot.user_id))
            slot.reminder_sent = True
            await session.commit()
            if user and user.notifications_enabled and not user.is_banned:
                text = (
                    f"👷 <b>تذكير انتهاء بناء [USER]</b>\n"
                    f"<code>{esc(slot.player_tag)}</code> — <b>{esc(slot.slot_label)}</b>\n"
                    f"المهمة: {esc(slot.task_name)}"
                    if user.language == "ar"
                    else f"👷 <b>Builder Reminder [USER]</b>\n"
                    f"<code>{esc(slot.player_tag)}</code> — <b>{esc(slot.slot_label)}</b>\n"
                    f"Task: {esc(slot.task_name)}"
                )
                if bot is not None:
                    try:
                        await bot.send_message(user.telegram_id, text)
                    except Exception:
                        pass
                await log_notification(
                    session, user_id=user.id, event_type="builder_reminder", summary=text[:400]
                )
                sent += 1
    return sent


async def run_ai_management_cycle(bot: Bot | None, db: Database, coc: CoCApiClient) -> int:
    """Evaluate active AIPlayerConfig records, verify real API upgrades, and send daily reports."""
    if not coc.is_configured:
        return 0
    now = _utcnow()
    processed = 0
    async with db.session() as session:
        res = await session.execute(select(AIPlayerConfig).where(AIPlayerConfig.mode == "active"))
        configs = res.scalars().all()
        for cfg in configs:
            user = await session.scalar(select(User).where(User.id == cfg.user_id))
            if user is None or user.is_banned or not user.notifications_enabled:
                continue
            try:
                resp = await coc.get_player(cfg.player_tag, force_refresh=True)
                summary = PlayerSummary.from_api(resp.data)
                await record_player_snapshot(session, summary, min_gap_minutes=60)
                tasks = await evaluate_village_and_build_queue(session, cfg, summary, lang=user.language)
                processed += 1

                due_daily = cfg.last_daily_report_at is None or (
                    now - _as_utc(cfg.last_daily_report_at) >= timedelta(hours=24)
                )
                if due_daily:
                    report = format_ai_daily_report(cfg, tasks, user.language)
                    cfg.last_daily_report_at = now
                    await session.commit()
                    if bot is not None:
                        try:
                            await bot.send_message(user.telegram_id, report)
                        except Exception as send_exc:
                            logger.warning("Failed sending AI daily report to %s: %s", user.telegram_id, send_exc)
                    await log_notification(
                        session,
                        user_id=user.id,
                        event_type="ai_daily_report",
                        summary=report[:450],
                    )
            except Exception as exc:
                logger.warning("AI cycle failed for %s: %s", cfg.player_tag, exc)
    return processed


def build_scheduler(
    *, bot: Bot, db: Database, coc: CoCApiClient, settings: Settings
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        run_monitoring_cycle,
        "interval",
        minutes=settings.monitor_check_interval_minutes,
        args=[bot, db, coc],
        id="monitoring_cycle",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        run_builder_reminders,
        "interval",
        minutes=settings.reminder_check_interval_minutes,
        args=[bot, db],
        id="builder_reminders",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        run_ai_management_cycle,
        "interval",
        minutes=max(15, settings.monitor_check_interval_minutes * 3),
        args=[bot, db, coc],
        id="ai_management_cycle",
        max_instances=1,
        coalesce=True,
    )
    return scheduler
