from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import clamp_text, esc
from app.db.models import AIExecutionTask, AIPlayerConfig, ManualBuilderSlot
from app.services.coc_api.models import PlayerSummary

DEFAULT_PRIORITIES: dict[str, int] = {
    "heroes": 85,
    "army": 80,
    "farming": 75,
    "defenses": 65,
    "walls": 55,
    "attack_plan": 70,
    "capital": 45,
}

BLOCKED_API_REASON_AR = (
    "غير مدعوم عبر API الرسمي: واجهة api.clashofclans.com للقراءة فقط ولا تسمح "
    "بجمع الموارد أو بدء الترقيات أو تدريب الجيش أو الهجوم التلقائي، كما تمنع شروط "
    "سوبرسيل البوتات وأتمتة اللعب (حظر دائم). البديل: تخطيط ذكي + تحقق تلقائي عند تغير المستوى في API."
)
BLOCKED_API_REASON_EN = (
    "Unsupported by official API: api.clashofclans.com is read-only and cannot collect "
    "resources, start upgrades, train armies, or launch attacks. Supercell ToS strictly "
    "prohibits gameplay bots (permanent bans). Alternative: smart planning + automatic API verification."
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _blocked_reason(lang: str) -> str:
    return BLOCKED_API_REASON_AR if lang == "ar" else BLOCKED_API_REASON_EN


@dataclass(slots=True)
class ParsedDirective:
    focus_strategy: str | None = None
    save_gems: bool | None = None
    priorities_delta: dict[str, int] = field(default_factory=dict)
    request_attack_strategy: bool = False
    request_gameplay_automation: bool = False
    matched_intents: list[str] = field(default_factory=list)


def parse_instruction(text: str) -> ParsedDirective:
    """Deterministic bilingual (Arabic + English) natural-language instruction parser."""
    raw = (text or "").strip().lower()
    d = ParsedDirective()
    if not raw:
        return d

    # Farming
    if any(k in raw for k in ("farm", "loot", "resource", "collect", "زراعة", "موارد", "تجميع", "جمع", "نهب", "غنائم")):
        d.priorities_delta["farming"] = 95
        d.matched_intents.append("farming")

    # Defenses / Buildings
    if any(k in raw for k in ("defense", "defence", "building", "دفاع", "دفاعات", "مباني", "مبنى")):
        d.priorities_delta["defenses"] = 92
        d.matched_intents.append("defenses")

    # Walls
    if any(k in raw for k in ("wall", "walls", "جدار", "جدران", "سور", "أسوار", "اسوار")):
        d.priorities_delta["walls"] = 94
        d.matched_intents.append("walls")

    # Heroes
    if any(k in raw for k in ("hero", "heroes", "queen", "king", "warden", "champion", "بطل", "أبطال", "ابطال", "ملكة", "ملك")):
        d.priorities_delta["heroes"] = 98
        d.matched_intents.append("heroes")

    # Army / Lab / Offense
    if any(k in raw for k in ("army", "troop", "spell", "lab", "offense", "جيش", "جنود", "تعاويذ", "مختبر", "هجوم")):
        d.priorities_delta["army"] = 96
        d.matched_intents.append("army")

    # Gem saving policy
    if any(k in raw for k in ("save gem", "no gem", "keep gem", "وفر الجواهر", "لا تصرف", "احفظ الجواهر", "جواهر")):
        d.save_gems = True
        d.matched_intents.append("save_gems")
    elif any(k in raw for k in ("spend gem", "use gem", "اصرف الجواهر", "استخدم الجواهر")):
        d.save_gems = False
        d.matched_intents.append("spend_gems")

    # Attack strategy
    if any(k in raw for k in ("attack strat", "prepare an attack", "war strat", "استراتيجية هجوم", "خطة هجوم", "تشكيلة")):
        d.request_attack_strategy = True
        d.priorities_delta["attack_plan"] = 95
        d.matched_intents.append("attack_strategy")

    # Detect explicit request for autonomous gameplay / takeover
    if any(
        k in raw
        for k in (
            "play for me", "auto play", "autoplay", "take over", "auto attack",
            "upgrade automatically", "without human", "العب", "تلقائيا", "تلقائياً",
            "دون تدخل", "تولي القرية", "استلامها جاهزة", "هجم تلقائي",
        )
    ):
        d.request_gameplay_automation = True
        d.matched_intents.append("gameplay_automation_requested")

    # Infer high-level focus strategy
    if "farming" in d.matched_intents and "defenses" in d.matched_intents:
        d.focus_strategy = "farming_defenses"
    elif "army" in d.matched_intents:
        d.focus_strategy = "army_offense"
    elif "heroes" in d.matched_intents:
        d.focus_strategy = "heroes"
    elif "walls" in d.matched_intents:
        d.focus_strategy = "walls"
    elif "farming" in d.matched_intents:
        d.focus_strategy = "farming"
    elif "defenses" in d.matched_intents:
        d.focus_strategy = "defenses"

    return d


def recommend_attack_strategy(summary: PlayerSummary | None, lang: str = "ar") -> str:
    """Build a practical attack strategy recommendation strictly from real [API] unlocked units."""
    if summary is None:
        return (
            "أضف بيانات لاعب من API الرسمي أولاً لتوليد استراتيجية هجوم مخصصة."
            if lang == "ar"
            else "Fetch official API player data first to generate a tailored attack strategy."
        )

    th = summary.town_hall_level
    top_troops = sorted(summary.home_troops, key=lambda t: t.level, reverse=True)
    top_spells = sorted(summary.spells, key=lambda s: s.level, reverse=True)
    troop_names = {t.name for t in summary.home_troops if t.level > 0}

    if th >= 13 and "Root Rider" in troop_names:
        core = "Root Rider + Valkyrie Smash"
    elif th >= 11 and "Electro Dragon" in troop_names:
        core = "Electro Dragon + Balloons (Air Funnel)"
    elif th >= 9 and "Dragon" in troop_names:
        core = "Mass Dragons + Lightning/Rage"
    elif "Hog Rider" in troop_names:
        core = "Hog Rider + Heal Hybrid"
    else:
        core = "Giants + Wizards / Barch Farming"

    best_t = ", ".join(f"{t.name} Lv{t.level}" for t in top_troops[:4]) or "—"
    best_s = ", ".join(f"{s.name} Lv{s.level}" for s in top_spells[:3]) or "—"
    if lang == "ar":
        return (
            f"🎯 <b>استراتيجية مقترحة [EST من بيانات API] — TH{th}:</b>\n"
            f"• التشكيلة: <b>{esc(core)}</b>\n"
            f"• أقوى قواتك المتاحة: {esc(best_t)}\n"
            f"• أفضل التعاويذ: {esc(best_s)}"
        )
    return (
        f"🎯 <b>Recommended Strategy [EST from API] — TH{th}:</b>\n"
        f"• Archetype: <b>{esc(core)}</b>\n"
        f"• Strongest unlocked troops: {esc(best_t)}\n"
        f"• Best spells: {esc(best_s)}"
    )


async def get_or_create_ai_config(
    session: AsyncSession, user_id: int, player_tag: str
) -> AIPlayerConfig:
    cfg = await session.scalar(
        select(AIPlayerConfig).where(
            AIPlayerConfig.user_id == user_id, AIPlayerConfig.player_tag == player_tag
        )
    )
    if cfg is None:
        cfg = AIPlayerConfig(
            user_id=user_id,
            player_tag=player_tag,
            mode="stopped",
            focus_strategy="balanced",
            save_gems=True,
            priorities_json=dict(DEFAULT_PRIORITIES),
        )
        session.add(cfg)
        await session.commit()
        await session.refresh(cfg)
    return cfg


async def apply_nl_instruction(
    session: AsyncSession,
    cfg: AIPlayerConfig,
    text: str,
    summary: PlayerSummary | None,
    lang: str = "ar",
) -> tuple[ParsedDirective, list[AIExecutionTask]]:
    """Parse a natural-language directive, recalculate priorities, and rebuild the task queue."""
    parsed = parse_instruction(text)
    priorities = dict(DEFAULT_PRIORITIES)
    priorities.update(cfg.priorities_json or {})
    for k, v in parsed.priorities_delta.items():
        priorities[k] = v
    cfg.priorities_json = priorities
    cfg.last_instruction = text.strip()[:600]
    if parsed.focus_strategy:
        cfg.focus_strategy = parsed.focus_strategy
    if parsed.save_gems is not None:
        cfg.save_gems = parsed.save_gems
    if summary is not None:
        cfg.recommended_army = recommend_attack_strategy(summary, lang)
    await session.commit()

    tasks = await evaluate_village_and_build_queue(session, cfg, summary, lang=lang)
    return parsed, tasks


async def _upsert_task(
    session: AsyncSession,
    *,
    user_id: int,
    player_tag: str,
    task_key: str,
    category: str,
    title: str,
    description: str,
    priority_score: int,
    execution_mode: str,
    status: str,
    verified_by: str | None = None,
    blocked_reason: str | None = None,
    target_name: str | None = None,
    baseline_level: int | None = None,
) -> AIExecutionTask:
    existing = await session.scalar(
        select(AIExecutionTask).where(
            AIExecutionTask.user_id == user_id,
            AIExecutionTask.player_tag == player_tag,
            AIExecutionTask.task_key == task_key,
        )
    )
    now = _utcnow()
    if existing is None:
        existing = AIExecutionTask(
            user_id=user_id,
            player_tag=player_tag,
            task_key=task_key,
            category=category,
            title=title[:155],
            description=description,
            priority_score=priority_score,
            execution_mode=execution_mode,
            status=status,
            verified_by=verified_by,
            blocked_reason=blocked_reason,
            target_name=target_name,
            baseline_level=baseline_level,
            completed_at=now if status == "completed" else None,
        )
        session.add(existing)
    else:
        # Preserve genuine API-verified completion unless a new higher target replaces it
        if existing.status == "completed" and existing.verified_by == "api_snapshot" and status != "completed":
            if baseline_level is not None and existing.baseline_level is not None and baseline_level <= existing.baseline_level:
                return existing
        existing.title = title[:155]
        existing.description = description
        existing.priority_score = priority_score
        existing.execution_mode = execution_mode
        existing.status = status
        existing.verified_by = verified_by
        existing.blocked_reason = blocked_reason
        if target_name is not None:
            existing.target_name = target_name
        if baseline_level is not None:
            existing.baseline_level = baseline_level
        if status == "completed" and existing.completed_at is None:
            existing.completed_at = now
    return existing


async def verify_completed_upgrades_from_api(
    session: AsyncSession, cfg: AIPlayerConfig, summary: PlayerSummary
) -> int:
    """Verify if any tracked hero/troop/spell task actually upgraded in the real [API] snapshot."""
    res = await session.execute(
        select(AIExecutionTask).where(
            AIExecutionTask.user_id == cfg.user_id,
            AIExecutionTask.player_tag == cfg.player_tag,
            AIExecutionTask.status != "completed",
            AIExecutionTask.target_name.is_not(None),
            AIExecutionTask.baseline_level.is_not(None),
        )
    )
    tasks = res.scalars().all()
    lookup: dict[str, int] = {}
    for h in summary.heroes:
        lookup[h.name] = h.level
    for t in summary.home_troops:
        lookup[t.name] = t.level
    for s in summary.spells:
        lookup[s.name] = s.level

    verified_count = 0
    now = _utcnow()
    for task in tasks:
        cur_lvl = lookup.get(task.target_name or "")
        if cur_lvl is not None and task.baseline_level is not None and cur_lvl > task.baseline_level:
            task.status = "completed"
            task.verified_by = "api_snapshot"
            task.completed_at = now
            task.blocked_reason = None
            verified_count += 1
    if verified_count:
        await session.commit()
    return verified_count


async def evaluate_village_and_build_queue(
    session: AsyncSession,
    cfg: AIPlayerConfig,
    summary: PlayerSummary | None,
    *,
    lang: str = "ar",
) -> list[AIExecutionTask]:
    """Run one honest AI planning & verification cycle and return the prioritized queue."""
    priorities = dict(DEFAULT_PRIORITIES)
    priorities.update(cfg.priorities_json or {})
    reason = _blocked_reason(lang)

    if summary is not None:
        await verify_completed_upgrades_from_api(session, cfg, summary)
        cfg.recommended_army = recommend_attack_strategy(summary, lang)

    # ---- AUTO_VERIFIED tasks (genuinely executed by this bot via official API & local engine) ----
    await _upsert_task(
        session,
        user_id=cfg.user_id,
        player_tag=cfg.player_tag,
        task_key="auto_api_sync",
        category="monitoring",
        title="مزامنة بيانات القرية من API الرسمي" if lang == "ar" else "Sync village data from official API",
        description="Official GET /players/{tag} read & snapshot verification.",
        priority_score=100,
        execution_mode="AUTO_VERIFIED",
        status="completed" if summary is not None else "queued",
        verified_by="api_snapshot" if summary is not None else None,
    )

    if summary is not None:
        await _upsert_task(
            session,
            user_id=cfg.user_id,
            player_tag=cfg.player_tag,
            task_key="auto_attack_strategy",
            category="attack_plan",
            title="إعداد استراتيجية هجوم مخصصة [EST]" if lang == "ar" else "Generate tailored attack strategy [EST]",
            description=cfg.recommended_army or "",
            priority_score=priorities.get("attack_plan", 70),
            execution_mode="AUTO_VERIFIED",
            status="completed",
            verified_by="engine",
        )

    # ---- BLOCKED_UNSUPPORTED in-game tasks (explicitly never faked!) ----
    # 1. Resource collection
    await _upsert_task(
        session,
        user_id=cfg.user_id,
        player_tag=cfg.player_tag,
        task_key="ingame_collect_resources",
        category="resource_collection",
        title="جمع الموارد داخل اللعبة" if lang == "ar" else "Collect in-game resources",
        description="Manual action required inside Clash of Clans.",
        priority_score=priorities.get("farming", 75),
        execution_mode="BLOCKED_UNSUPPORTED",
        status="blocked_unsupported",
        blocked_reason=reason,
    )

    # 2. Hero upgrade recommendation (lowest hero vs maxLevel from real [API])
    if summary is not None:
        upgradable_heroes = [h for h in summary.home_heroes if h.max_level > 0 and h.level < h.max_level]
        if upgradable_heroes:
            target_h = sorted(upgradable_heroes, key=lambda h: h.level / h.max_level)[0]
            await _upsert_task(
                session,
                user_id=cfg.user_id,
                player_tag=cfg.player_tag,
                task_key=f"hero_up_{target_h.name.lower().replace(' ', '_')}_{target_h.level}",
                category="hero_upgrade",
                title=(
                    f"ترقية البطل {target_h.name} ({target_h.level} → {target_h.level + 1})"
                    if lang == "ar"
                    else f"Upgrade {target_h.name} ({target_h.level} → {target_h.level + 1})"
                ),
                description=f"API progress: {target_h.level}/{target_h.max_level}",
                priority_score=priorities.get("heroes", 85),
                execution_mode="BLOCKED_UNSUPPORTED",
                status="blocked_unsupported",
                blocked_reason=reason,
                target_name=target_h.name,
                baseline_level=target_h.level,
            )

        # 3. Army/Lab upgrade recommendation (real [API])
        upgradable_troops = [t for t in summary.home_troops if t.max_level > 0 and t.level < t.max_level]
        if upgradable_troops:
            target_t = sorted(upgradable_troops, key=lambda t: t.level / t.max_level)[0]
            await _upsert_task(
                session,
                user_id=cfg.user_id,
                player_tag=cfg.player_tag,
                task_key=f"army_up_{target_t.name.lower().replace(' ', '_')}_{target_t.level}",
                category="army_upgrade",
                title=(
                    f"ترقية {target_t.name} ({target_t.level} → {target_t.level + 1})"
                    if lang == "ar"
                    else f"Upgrade {target_t.name} ({target_t.level} → {target_t.level + 1})"
                ),
                description=f"API progress: {target_t.level}/{target_t.max_level}",
                priority_score=priorities.get("army", 80),
                execution_mode="BLOCKED_UNSUPPORTED",
                status="blocked_unsupported",
                blocked_reason=reason,
                target_name=target_t.name,
                baseline_level=target_t.level,
            )

    # 4. Defenses / building upgrade
    await _upsert_task(
        session,
        user_id=cfg.user_id,
        player_tag=cfg.player_tag,
        task_key="ingame_upgrade_defenses",
        category="building_upgrade",
        title="بدء ترقية الدفاعات والمباني" if lang == "ar" else "Start defense & building upgrades",
        description="Track manually under Village Inspection / Dev Manager.",
        priority_score=priorities.get("defenses", 65),
        execution_mode="BLOCKED_UNSUPPORTED",
        status="blocked_unsupported",
        blocked_reason=reason,
    )

    # 5. Wall upgrades
    await _upsert_task(
        session,
        user_id=cfg.user_id,
        player_tag=cfg.player_tag,
        task_key="ingame_upgrade_walls",
        category="wall_upgrade",
        title="ترقية الجدران بالفائض" if lang == "ar" else "Upgrade walls with excess loot",
        description="Cannot execute inside game client; use manual wall tracker.",
        priority_score=priorities.get("walls", 55),
        execution_mode="BLOCKED_UNSUPPORTED",
        status="blocked_unsupported",
        blocked_reason=reason,
    )

    # 6. Auto attack & army training
    await _upsert_task(
        session,
        user_id=cfg.user_id,
        player_tag=cfg.player_tag,
        task_key="ingame_auto_attack",
        category="attack_execution",
        title="تدريب الجيش وتنفيذ الهجمات تلقائياً" if lang == "ar" else "Auto-train army & execute attacks",
        description="Prohibited by Supercell ToS; use the recommended strategy manually.",
        priority_score=max(40, priorities.get("farming", 75) - 10),
        execution_mode="BLOCKED_UNSUPPORTED",
        status="blocked_unsupported",
        blocked_reason=reason,
    )

    cfg.last_evaluated_at = _utcnow()
    await session.commit()
    return await list_ai_tasks(session, cfg.user_id, cfg.player_tag)


async def list_ai_tasks(
    session: AsyncSession, user_id: int, player_tag: str
) -> list[AIExecutionTask]:
    res = await session.execute(
        select(AIExecutionTask)
        .where(AIExecutionTask.user_id == user_id, AIExecutionTask.player_tag == player_tag)
        .order_by(desc(AIExecutionTask.priority_score), AIExecutionTask.id)
    )
    return list(res.scalars().all())


async def format_ai_status_report(
    session: AsyncSession, cfg: AIPlayerConfig, lang: str = "ar"
) -> str:
    tasks = await list_ai_tasks(session, cfg.user_id, cfg.player_tag)
    completed = [t for t in tasks if t.status == "completed"]
    blocked = [t for t in tasks if t.status == "blocked_unsupported"]
    pending = [t for t in tasks if t.status in {"queued", "in_progress", "paused"}]

    slots = (
        await session.execute(
            select(ManualBuilderSlot).where(
                ManualBuilderSlot.user_id == cfg.user_id,
                ManualBuilderSlot.player_tag == cfg.player_tag,
            )
        )
    ).scalars().all()

    mode_badge = {
        "active": ("🟢 نشط (تخطيط ومراقبة تلقائية)", "🟢 ACTIVE (Auto Planning & Monitoring)"),
        "paused": ("🟡 متوقف مؤقتاً", "🟡 PAUSED"),
        "stopped": ("🔴 متوقف", "🔴 STOPPED"),
    }.get(cfg.mode, (cfg.mode, cfg.mode))[0 if lang == "ar" else 1]

    gem_txt = (
        ("🔒 حفظ الجواهر مفعّل" if cfg.save_gems else "🔓 إنفاق الجواهر مسموح (كتوصية)")
        if lang == "ar"
        else ("🔒 Save Gems Policy ON" if cfg.save_gems else "🔓 Gem Spending Allowed (policy)")
    )

    if lang == "ar":
        return clamp_text(
            f"🤖 <b>حالة المدير الذكي — {esc(cfg.player_tag)}</b>\n"
            f"• الوضع: {mode_badge}\n"
            f"• الاستراتيجية: <code>{esc(cfg.focus_strategy)}</code> | {gem_txt}\n"
            f"• آخر توجيه: <i>{esc(cfg.last_instruction or '—')}</i>\n\n"
            f"📊 <b>ملخص المهام:</b>\n"
            f"• ✅ مكتملة (متحقق منها): <b>{len(completed)}</b>\n"
            f"• ⏳ معلقة/قيد المتابعة: <b>{len(pending)}</b>\n"
            f"• 🚫 محظورة (غير مدعومة في API الرسمي): <b>{len(blocked)}</b>\n"
            f"• 👷 عمال مسجلون يدوياً [USER]: <b>{len(slots)}</b>\n\n"
            f"<i>لا يدّعي البوت تنفيذ أي إجراء داخل اللعبة أو هجوم أو ترقية دون تحقق فعلي من API الرسمي.</i>"
        )
    return clamp_text(
        f"🤖 <b>AI Manager Status — {esc(cfg.player_tag)}</b>\n"
        f"• Mode: {mode_badge}\n"
        f"• Strategy: <code>{esc(cfg.focus_strategy)}</code> | {gem_txt}\n"
        f"• Last directive: <i>{esc(cfg.last_instruction or '—')}</i>\n\n"
        f"📊 <b>Task Queue Summary:</b>\n"
        f"• ✅ Completed (verified): <b>{len(completed)}</b>\n"
        f"• ⏳ Pending / tracking: <b>{len(pending)}</b>\n"
        f"• 🚫 Blocked (unsupported by official API): <b>{len(blocked)}</b>\n"
        f"• 👷 Manual builder slots [USER]: <b>{len(slots)}</b>\n\n"
        f"<i>Actions inside the game client are never fabricated or marked completed without real API verification.</i>"
    )


def format_ai_priorities(cfg: AIPlayerConfig, tasks: list[AIExecutionTask], lang: str = "ar") -> str:
    lines = []
    for t in tasks[:12]:
        icon = (
            "✅" if t.status == "completed"
            else ("🚫" if t.status == "blocked_unsupported" else "⏳")
        )
        ver = f" [{t.verified_by}]" if t.verified_by else ""
        lines.append(f"{icon} <b>P{t.priority_score}</b> — {esc(t.title)} <code>{t.execution_mode}</code>{ver}")

    head = (
        f"📋 <b>قائمة الأولويات الديناميكية — {esc(cfg.player_tag)}</b>\n"
        f"الاستراتيجية: <code>{esc(cfg.focus_strategy)}</code>\n\n"
        if lang == "ar"
        else f"📋 <b>Dynamic Priority Queue — {esc(cfg.player_tag)}</b>\n"
        f"Strategy: <code>{esc(cfg.focus_strategy)}</code>\n\n"
    )
    footer = (
        "\n\n<i>🚫 = إجراء داخل اللعبة غير مدعوم في API الرسمي (تحتاج تنفيذه يدوياً، وسيتحقق البوت تلقائياً بعد تغير المستوى).</i>"
        if lang == "ar"
        else "\n\n<i>🚫 = In-game action unsupported by official API (perform manually; bot verifies automatically via API snapshots).</i>"
    )
    return clamp_text(head + ("\n".join(lines) or "—") + footer)


def format_ai_daily_report(
    cfg: AIPlayerConfig, tasks: list[AIExecutionTask], lang: str = "ar"
) -> str:
    done = [t for t in tasks if t.status == "completed"]
    blocked = [t for t in tasks if t.status == "blocked_unsupported"]
    done_lines = [f"  • ✅ {esc(t.title)} ({esc(t.verified_by or 'verified')})" for t in done[:8]] or ["  • —"]
    blk_lines = [f"  • 🚫 [P{t.priority_score}] {esc(t.title)}" for t in blocked[:8]] or ["  • —"]
    strat = cfg.recommended_army or ""

    if lang == "ar":
        return clamp_text(
            f"📅 <b>التقرير اليومي للمدير الذكي — {esc(cfg.player_tag)}</b>\n"
            f"الوضع: <code>{cfg.mode}</code> | الاستراتيجية: <code>{esc(cfg.focus_strategy)}</code>\n\n"
            f"<b>✅ مهام مكتملة ومتحقق منها:</b>\n" + "\n".join(done_lines) + "\n\n"
            f"<b>🚫 مهام داخل اللعبة غير مدعومة (توصيات تنفيذ يدوي):</b>\n" + "\n".join(blk_lines) + "\n\n"
            + strat + "\n\n"
            f"<i>السبب: {_blocked_reason('ar')}</i>"
        )
    return clamp_text(
        f"📅 <b>AI Manager Daily Report — {esc(cfg.player_tag)}</b>\n"
        f"Mode: <code>{cfg.mode}</code> | Strategy: <code>{esc(cfg.focus_strategy)}</code>\n\n"
        f"<b>✅ Completed & Verified:</b>\n" + "\n".join(done_lines) + "\n\n"
        f"<b>🚫 Blocked In-Game Actions (Manual Recommendations):</b>\n" + "\n".join(blk_lines) + "\n\n"
        + strat + "\n\n"
        f"<i>Reason: {_blocked_reason('en')}</i>"
    )
