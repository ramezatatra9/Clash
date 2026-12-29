from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.db.models import PlayerSnapshot
from app.services.coc_api.models import PlayerSummary


@dataclass(slots=True)
class AgeEstimate:
    estimated_years_min: float
    estimated_years_max: float
    estimated_year_label: str
    signals: list[str]
    confidence_ar: str
    confidence_en: str


def progress_bar(current: int | float, target: int | float, width: int = 10) -> str:
    if target <= 0:
        return "░" * width + " 0%"
    ratio = max(0.0, min(1.0, float(current) / float(target)))
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled) + f" {int(round(ratio * 100))}%"


def compute_completion_ratio(units: list[Any]) -> tuple[int, int, float]:
    """Sum current level vs API-reported maxLevel across units."""
    cur = sum(u.level for u in units if u.max_level > 0)
    mx = sum(u.max_level for u in units if u.max_level > 0)
    pct = round((cur / mx) * 100, 1) if mx else 0.0
    return cur, mx, pct


def compute_rush_indicator(summary: PlayerSummary) -> tuple[float, str, str]:
    """Heuristic indicator [EST] comparing Home hero progress to expected progress."""
    cur, mx, hero_pct = compute_completion_ratio(summary.home_heroes)
    if mx == 0:
        return 0.0, "غير متاح (لا يوجد أبطال بعد)", "N/A (no heroes unlocked yet)"
    if hero_pct >= 85:
        return hero_pct, "ممتاز / متوازن جداً", "Excellent / Well-Maxed"
    if hero_pct >= 65:
        return hero_pct, "جيد (تقدم متوسط)", "Good (balanced progress)"
    if hero_pct >= 45:
        return hero_pct, "متأخر قليلاً (يُنصح بالتركيز على الأبطال)", "Slightly rushed (prioritize heroes)"
    return hero_pct, "متسرع بشكل ملحوظ [EST]", "Noticeably rushed [EST]"


def estimate_account_age(
    summary: PlayerSummary,
    *,
    first_seen_at: datetime | None = None,
    lang: str = "ar",
) -> AgeEstimate:
    """Estimate Clash of Clans account age transparently as [EST].

    NOTE: The official Clash of Clans API does NOT expose account creation dates.
    This uses soft heuristics (Nice and Tidy obstacle achievement, XP, TH level,
    war stars, first-seen snapshot) and clearly communicates uncertainty.
    """
    signals: list[str] = []
    score_years = 0.0

    # Nice and Tidy: ~3 obstacles/day (~1,000 obstacles/year with active clearing)
    tidy = summary.get_achievement("Nice and Tidy")
    tidy_val = tidy.value if tidy else 0
    if tidy_val > 0:
        tidy_yrs = min(11.5, tidy_val / 950.0)
        score_years = max(score_years, tidy_yrs)
        if lang == "ar":
            signals.append(f"🌿 إزالة العوائق (Nice and Tidy): {tidy_val:,} (~{tidy_yrs:.1f} سنة)")
        else:
            signals.append(f"🌿 Nice and Tidy obstacles cleared: {tidy_val:,} (~{tidy_yrs:.1f} yrs)")

    # Experience level soft signal
    exp_yrs = min(10.0, summary.exp_level / 32.0)
    if summary.exp_level > 0:
        score_years = max(score_years, exp_yrs * 0.65)
        if lang == "ar":
            signals.append(f"⭐ مستوى الخبرة (XP): {summary.exp_level}")
        else:
            signals.append(f"⭐ Experience Level (XP): {summary.exp_level}")

    # War Stars & Friend in Need soft signals
    fin = summary.get_achievement("Friend in Need")
    if fin and fin.value >= 25000:
        score_years = max(score_years, 2.0)
        signals.append(
            f"🤝 التبرعات التراكمية: {fin.value:,}" if lang == "ar" else f"🤝 Friend in Need donations: {fin.value:,}"
        )

    # First-seen bot snapshot gives a guaranteed lower bound inside this bot
    if first_seen_at is not None:
        dt = first_seen_at if first_seen_at.tzinfo else first_seen_at.replace(tzinfo=timezone.utc)
        seen_days = max(0, (datetime.now(timezone.utc) - dt).days)
        if lang == "ar":
            signals.append(f"📸 أول رصد داخل البوت: {dt.strftime('%Y-%m-%d')} ({seen_days} يوم)")
        else:
            signals.append(f"📸 First seen by this bot: {dt.strftime('%Y-%m-%d')} ({seen_days} days)")
        score_years = max(score_years, seen_days / 365.25)

    if summary.town_hall_level >= 15:
        score_years = max(score_years, 2.2)

    low = max(0.1, round(score_years * 0.75, 1))
    high = max(low + 0.5, round(min(13.5, score_years * 1.25 + 0.6), 1))
    est_mid_year = datetime.now(timezone.utc).year - int(round((low + high) / 2))

    if tidy_val >= 1500:
        conf_ar, conf_en = "متوسطة (بناءً على نشاط إزالة العوائق)", "Medium (based on obstacle clearing)"
    else:
        conf_ar, conf_en = "منخفضة (يُنصح بإدخال التاريخ الفعلي يدوياً)", "Low (consider saving confirmed date)"

    return AgeEstimate(
        estimated_years_min=low,
        estimated_years_max=high,
        estimated_year_label=f"~{est_mid_year}",
        signals=signals,
        confidence_ar=conf_ar,
        confidence_en=conf_en,
    )


def compute_snapshot_diff(old: PlayerSnapshot, current: PlayerSummary) -> dict[str, Any]:
    """Compute structured differences between a historical snapshot and a live PlayerSummary."""
    hero_changes: list[tuple[str, int, int]] = []
    old_heroes = old.heroes_json or {}
    for hero in current.heroes:
        prev = int(old_heroes.get(hero.name, 0) or 0)
        if hero.level > prev:
            hero_changes.append((hero.name, prev, hero.level))

    troop_changes: list[tuple[str, int, int]] = []
    old_troops = old.troops_json or {}
    for key, lvl in current.troop_levels_map.items():
        prev = int(old_troops.get(key, 0) or 0)
        if lvl > prev:
            _, name = key.split(":", 1) if ":" in key else ("home", key)
            troop_changes.append((name, prev, lvl))

    spell_changes: list[tuple[str, int, int]] = []
    old_spells = old.spells_json or {}
    for name, lvl in current.spell_levels_map.items():
        prev = int(old_spells.get(name, 0) or 0)
        if lvl > prev:
            spell_changes.append((name, prev, lvl))

    cur_stars, _ = current.total_achievement_stars
    return {
        "captured_at": old.captured_at,
        "th_delta": current.town_hall_level - old.town_hall_level,
        "exp_delta": current.exp_level - old.exp_level,
        "trophies_delta": current.trophies - old.trophies,
        "war_stars_delta": current.war_stars - old.war_stars,
        "attack_wins_delta": current.attack_wins - old.attack_wins,
        "donations_delta": current.donations - old.donations,
        "capital_delta": current.clan_capital_contributions - old.capital_contributions,
        "achievement_stars_delta": cur_stars - old.achievement_stars,
        "clan_changed": (old.clan_tag or "") != (current.clan_tag or ""),
        "old_clan_name": old.clan_name,
        "hero_changes": hero_changes,
        "troop_changes": troop_changes[:12],
        "spell_changes": spell_changes[:8],
    }


def summarize_village_export_json(payload: dict[str, Any]) -> dict[str, int | str]:
    """Read-only summary of an optional user-provided in-game Village Data Export JSON.

    Contains NO automation and requires NO credentials. Only counts top-level categories.
    """
    tag = str(payload.get("tag", ""))
    def _count(key: str) -> int:
        items = payload.get(key)
        if isinstance(items, list):
            return sum(int(i.get("cnt", 1) or 1) for i in items if isinstance(i, dict))
        return 0

    return {
        "tag": tag,
        "buildings": _count("buildings"),
        "traps": _count("traps"),
        "decos": _count("decos"),
        "obstacles": _count("obstacles"),
        "units": _count("units"),
        "spells": _count("spells"),
        "heroes": _count("heroes"),
        "buildings2": _count("buildings2"),
    }


def format_remaining_time(end_time_iso: str | None, lang: str = "ar") -> str:
    """Parse CoC compact ISO time (e.g. '20261229T200000.000Z') and return remaining time."""
    if not end_time_iso:
        return "—"
    try:
        dt = datetime.strptime(end_time_iso, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return end_time_iso
    delta = dt - datetime.now(timezone.utc)
    total_sec = int(delta.total_seconds())
    if total_sec <= 0:
        return "انتهى" if lang == "ar" else "Ended"
    hours, rem = divmod(total_sec, 3600)
    minutes = rem // 60
    if hours >= 24:
        days, hours = divmod(hours, 24)
        return f"{days}ي {hours}س" if lang == "ar" else f"{days}d {hours}h"
    return f"{hours}س {minutes}د" if lang == "ar" else f"{hours}h {minutes}m"
