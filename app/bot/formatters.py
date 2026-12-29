from __future__ import annotations

from typing import Any

from app.core.constants import HERO_AR_NAMES
from app.core.security import clamp_text, esc
from app.services.analytics import (
    AgeEstimate,
    compute_completion_ratio,
    compute_rush_indicator,
    format_remaining_time,
    progress_bar,
)
from app.services.coc_api.models import PlayerSummary


def _hero_label(name: str, lang: str) -> str:
    if lang == "ar":
        ar = HERO_AR_NAMES.get(name)
        return f"{ar} ({name})" if ar else name
    return name


def format_player_profile(p: PlayerSummary, lang: str = "ar", *, stale: bool = False) -> str:
    earned, max_stars = p.total_achievement_stars
    hero_pct, rush_ar, rush_en = compute_rush_indicator(p)
    clan_txt = (
        f"{esc(p.clan_name)} (<code>{esc(p.clan_tag)}</code> Lv.{p.clan_level or '?'})"
        if p.clan_name
        else ("بدون كلان" if lang == "ar" else "No Clan")
    )
    th_weapon = f" ⭐{p.town_hall_weapon_level}" if p.town_hall_weapon_level else ""
    league_txt = esc(p.league_name) if p.league_name else ("غير مصنف" if lang == "ar" else "Unranked")
    bb_txt = (
        f"BH{p.builder_hall_level} | 🏆 {p.builder_base_trophies or 0:,} ({p.best_builder_base_trophies or 0:,})"
        if p.builder_hall_level
        else ("—" )
    )
    heroes_lines = [
        f"  • {_hero_label(h.name, lang)}: <b>{h.level}/{h.max_level}</b>"
        for h in p.home_heroes
    ] or ["  • —"]

    if lang == "ar":
        text = (
            f"👤 <b>تحليل اللاعب — [API]</b>\n"
            f"━━━━━━━━━━━━━━━\n"
            f"🏷️ <b>الاسم:</b> {esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
            f"🏰 <b>التاون هول:</b> TH{p.town_hall_level}{th_weapon} | ⭐ <b>الخبرة:</b> {p.exp_level}\n"
            f"🏆 <b>الكؤوس:</b> {p.trophies:,} | 🥇 <b>الأفضل:</b> {p.best_trophies:,}\n"
            f"🎖️ <b>الدوري:</b> {league_txt}\n"
            f"🛡️ <b>الكلان:</b> {clan_txt}\n"
            f"⚔️ <b>نجوم الحرب:</b> {p.war_stars:,} | 🗡️ <b>انتصارات:</b> {p.attack_wins:,}\n"
            f"🤝 <b>التبرعات:</b> {p.donations:,} ↑ | {p.donations_received:,} ↓\n"
            f"🏛️ <b>مساهمات العاصمة:</b> {p.clan_capital_contributions:,}\n"
            f"🏅 <b>الإنجازات:</b> {earned}/{max_stars} نجمة\n"
            f"🌙 <b>البيت الليلي:</b> {bb_txt}\n\n"
            f"👑 <b>أبطال القرية:</b>\n" + "\n".join(heroes_lines) + "\n\n"
            f"📊 <b>مؤشر توازن الأبطال [EST]:</b> {hero_pct}% — {rush_ar}"
        )
    else:
        text = (
            f"👤 <b>Player Analysis — [API]</b>\n"
            f"━━━━━━━━━━━━━━━\n"
            f"🏷️ <b>Name:</b> {esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
            f"🏰 <b>Town Hall:</b> TH{p.town_hall_level}{th_weapon} | ⭐ <b>XP:</b> {p.exp_level}\n"
            f"🏆 <b>Trophies:</b> {p.trophies:,} | 🥇 <b>Best:</b> {p.best_trophies:,}\n"
            f"🎖️ <b>League:</b> {league_txt}\n"
            f"🛡️ <b>Clan:</b> {clan_txt}\n"
            f"⚔️ <b>War Stars:</b> {p.war_stars:,} | 🗡️ <b>Attack Wins:</b> {p.attack_wins:,}\n"
            f"🤝 <b>Donations:</b> {p.donations:,} ↑ | {p.donations_received:,} ↓\n"
            f"🏛️ <b>Capital Contributions:</b> {p.clan_capital_contributions:,}\n"
            f"🏅 <b>Achievements:</b> {earned}/{max_stars} stars\n"
            f"🌙 <b>Builder Base:</b> {bb_txt}\n\n"
            f"👑 <b>Home Heroes:</b>\n" + "\n".join(heroes_lines) + "\n\n"
            f"📊 <b>Hero Balance [EST]:</b> {hero_pct}% — {rush_en}"
        )
    if stale:
        text += "\n<i>(Cached fallback)</i>"
    return clamp_text(text)


def format_heroes_and_army(p: PlayerSummary, lang: str = "ar") -> str:
    h_cur, h_max, h_pct = compute_completion_ratio(p.home_heroes)
    t_cur, t_max, t_pct = compute_completion_ratio(p.home_troops)
    s_cur, s_max, s_pct = compute_completion_ratio(p.spells)

    def _grid(units: list[Any], limit: int = 24) -> str:
        if not units:
            return "—"
        lines = [f"• {esc(u.name)}: <b>{u.level}/{u.max_level}</b>" for u in units[:limit]]
        if len(units) > limit:
            lines.append(f"… +{len(units) - limit}")
        return "\n".join(lines)

    title = "⚔️ <b>الأبطال والجيش والمعدات — [API]</b>" if lang == "ar" else "⚔️ <b>Heroes, Equipment & Army — [API]</b>"
    eq_section = ""
    if p.hero_equipment:
        eq_title = "🧰 <b>معدات الأبطال:</b>" if lang == "ar" else "🧰 <b>Hero Equipment:</b>"
        eq_section = f"\n\n{eq_title}\n" + _grid(p.hero_equipment, 16)

    text = (
        f"{title}\n"
        f"<code>{esc(p.name)} ({esc(p.tag)}) — TH{p.town_hall_level}</code>\n\n"
        f"👑 <b>{'الأبطال' if lang == 'ar' else 'Heroes'}:</b> {h_cur}/{h_max} ({h_pct}%)\n"
        f"{_grid(p.home_heroes, 10)}\n\n"
        f"🗡️ <b>{'الجنود' if lang == 'ar' else 'Home Troops'}:</b> {t_cur}/{t_max} ({t_pct}%)\n"
        f"{_grid(p.home_troops, 20)}\n\n"
        f"🧪 <b>{'التعاويذ' if lang == 'ar' else 'Spells'}:</b> {s_cur}/{s_max} ({s_pct}%)\n"
        f"{_grid(p.spells, 15)}"
        f"{eq_section}"
    )
    return clamp_text(text)


def format_builder_base(p: PlayerSummary, lang: str = "ar") -> str:
    bh_heroes = [f"• {_hero_label(h.name, lang)}: <b>{h.level}/{h.max_level}</b>" for h in p.builder_heroes] or ["• —"]
    bh_troops = [f"• {esc(t.name)}: <b>{t.level}/{t.max_level}</b>" for t in p.builder_troops] or ["• —"]
    if lang == "ar":
        return clamp_text(
            f"🌙 <b>البيت الليلي (Builder Base) — [API]</b>\n"
            f"🏷️ {esc(p.name)} (<code>{esc(p.tag)}</code>)\n\n"
            f"🏠 <b>مستوى البيت الليلي:</b> BH{p.builder_hall_level or 0}\n"
            f"🏆 <b>الكؤوس:</b> {p.builder_base_trophies or 0:,} | 🥇 <b>الأفضل:</b> {p.best_builder_base_trophies or 0:,}\n"
            f"🎖️ <b>الدوري:</b> {esc(p.builder_league_name or '—')}\n\n"
            f"🤖 <b>الأبطال:</b>\n" + "\n".join(bh_heroes) + "\n\n"
            f"⚔️ <b>جنود البيت الليلي:</b>\n" + "\n".join(bh_troops[:18])
        )
    return clamp_text(
        f"🌙 <b>Builder Base — [API]</b>\n"
        f"🏷️ {esc(p.name)} (<code>{esc(p.tag)}</code>)\n\n"
        f"🏠 <b>Builder Hall:</b> BH{p.builder_hall_level or 0}\n"
        f"🏆 <b>Trophies:</b> {p.builder_base_trophies or 0:,} | 🥇 <b>Best:</b> {p.best_builder_base_trophies or 0:,}\n"
        f"🎖️ <b>League:</b> {esc(p.builder_league_name or '—')}\n\n"
        f"🤖 <b>Heroes:</b>\n" + "\n".join(bh_heroes) + "\n\n"
        f"⚔️ <b>Builder Troops:</b>\n" + "\n".join(bh_troops[:18])
    )


def format_achievements(p: PlayerSummary, lang: str = "ar") -> str:
    earned, mx = p.total_achievement_stars
    lines = []
    for a in p.achievements[:24]:
        stars = "⭐" * a.stars + "☆" * (3 - a.stars)
        lines.append(f"{stars} <b>{esc(a.name)}</b>: {a.value:,}/{a.target:,}")
    head = (
        f"🏅 <b>إنجازات اللاعب — [API]</b>\n{esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
        f"المجموع: <b>{earned}/{mx}</b> نجمة\n\n"
        if lang == "ar"
        else f"🏅 <b>Achievements — [API]</b>\n{esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
        f"Total: <b>{earned}/{mx}</b> stars\n\n"
    )
    return clamp_text(head + "\n".join(lines))


def format_account_age(
    p: PlayerSummary, est: AgeEstimate, *, confirmed_date: str | None = None, lang: str = "ar"
) -> str:
    sigs = "\n".join(f"• {esc(s)}" for s in est.signals) or "• —"
    if lang == "ar":
        confirmed = f"\n📌 <b>التاريخ المؤكد [USER]:</b> {esc(confirmed_date)}" if confirmed_date else ""
        return (
            f"⏳ <b>تقدير عمر الحساب — [EST]</b>\n"
            f"🏷️ {esc(p.name)} (<code>{esc(p.tag)}</code>)\n\n"
            f"📅 <b>النطاق التقديري:</b> {est.estimated_years_min} – {est.estimated_years_max} سنة (حوالي {est.estimated_year_label})\n"
            f"🎯 <b>درجة الثقة:</b> {est.confidence_ar}{confirmed}\n\n"
            f"🔎 <b>المؤشرات المستخدمة:</b>\n{sigs}\n\n"
            f"<i>⚠️ تنويه شفافية: لا يوفر API الرسمي تاريخ إنشاء الحساب الفعلي؛ القيمة المعروضة تقدير تقريبي فقط.</i>"
        )
    confirmed = f"\n📌 <b>Confirmed Date [USER]:</b> {esc(confirmed_date)}" if confirmed_date else ""
    return (
        f"⏳ <b>Account Age Estimate — [EST]</b>\n"
        f"🏷️ {esc(p.name)} (<code>{esc(p.tag)}</code>)\n\n"
        f"📅 <b>Estimated range:</b> {est.estimated_years_min} – {est.estimated_years_max} years ({est.estimated_year_label})\n"
        f"🎯 <b>Confidence:</b> {est.confidence_en}{confirmed}\n\n"
        f"🔎 <b>Signals used:</b>\n{sigs}\n\n"
        f"<i>⚠️ Transparency note: The official CoC API does not expose creation dates; this is an estimate only.</i>"
    )


def format_comparison(p1: PlayerSummary, p2: PlayerSummary, lang: str = "ar") -> str:
    def _row(label: str, v1: int | float, v2: int | float) -> str:
        win = "◀" if v1 > v2 else ("▶" if v2 > v1 else "=")
        return f"{label}: <b>{v1:,}</b> {win} <b>{v2:,}</b>"

    h1 = sum(h.level for h in p1.home_heroes)
    h2 = sum(h.level for h in p2.home_heroes)
    s1, _ = p1.total_achievement_stars
    s2, _ = p2.total_achievement_stars

    if lang == "ar":
        return clamp_text(
            f"🔟 <b>مقارنة اللاعبين — [API]</b>\n"
            f"🅰️ {esc(p1.name)} (<code>{esc(p1.tag)}</code>)\n"
            f"🅱️ {esc(p2.name)} (<code>{esc(p2.tag)}</code>)\n\n"
            + "\n".join([
                _row("🏰 التاون هول", p1.town_hall_level, p2.town_hall_level),
                _row("⭐ مستوى الخبرة", p1.exp_level, p2.exp_level),
                _row("🏆 الكؤوس", p1.trophies, p2.trophies),
                _row("🥇 أفضل كؤوس", p1.best_trophies, p2.best_trophies),
                _row("👑 مجموع الأبطال", h1, h2),
                _row("⚔️ نجوم الحرب", p1.war_stars, p2.war_stars),
                _row("🗡️ انتصارات الهجوم", p1.attack_wins, p2.attack_wins),
                _row("🤝 التبرعات", p1.donations, p2.donations),
                _row("🏛️ مساهمة العاصمة", p1.clan_capital_contributions, p2.clan_capital_contributions),
                _row("🏅 نجوم الإنجازات", s1, s2),
                _row("🌙 البيت الليلي", p1.builder_hall_level or 0, p2.builder_hall_level or 0),
            ])
        )
    return clamp_text(
        f"🔟 <b>Player Comparison — [API]</b>\n"
        f"🅰️ {esc(p1.name)} (<code>{esc(p1.tag)}</code>)\n"
        f"🅱️ {esc(p2.name)} (<code>{esc(p2.tag)}</code>)\n\n"
        + "\n".join([
            _row("🏰 Town Hall", p1.town_hall_level, p2.town_hall_level),
            _row("⭐ XP Level", p1.exp_level, p2.exp_level),
            _row("🏆 Trophies", p1.trophies, p2.trophies),
            _row("🥇 Best Trophies", p1.best_trophies, p2.best_trophies),
            _row("👑 Total Hero Levels", h1, h2),
            _row("⚔️ War Stars", p1.war_stars, p2.war_stars),
            _row("🗡️ Attack Wins", p1.attack_wins, p2.attack_wins),
            _row("🤝 Donations", p1.donations, p2.donations),
            _row("🏛️ Capital Contrib.", p1.clan_capital_contributions, p2.clan_capital_contributions),
            _row("🏅 Achievement Stars", s1, s2),
            _row("🌙 Builder Hall", p1.builder_hall_level or 0, p2.builder_hall_level or 0),
        ])
    )


def format_diff_report(p: PlayerSummary, diff: dict[str, Any], lang: str = "ar") -> str:
    def _signed(n: int) -> str:
        return f"+{n:,}" if n > 0 else f"{n:,}"

    dt_str = diff["captured_at"].strftime("%Y-%m-%d %H:%M UTC")
    hero_lines = [f"• {esc(n)}: {o} → {nw}" for n, o, nw in diff["hero_changes"]] or ["• —"]
    troop_lines = [f"• {esc(n)}: {o} → {nw}" for n, o, nw in diff["troop_changes"]] or ["• —"]

    if lang == "ar":
        return clamp_text(
            f"📈 <b>تقرير تتبع التقدم — [API]</b>\n"
            f"{esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
            f"🕒 مقارنة مع آخر لقطة: <code>{dt_str}</code>\n\n"
            f"🏰 TH: {_signed(diff['th_delta'])} | ⭐ XP: {_signed(diff['exp_delta'])}\n"
            f"🏆 الكؤوس: {_signed(diff['trophies_delta'])}\n"
            f"⚔️ نجوم الحرب: {_signed(diff['war_stars_delta'])}\n"
            f"🗡️ انتصارات الهجوم: {_signed(diff['attack_wins_delta'])}\n"
            f"🤝 التبرعات: {_signed(diff['donations_delta'])}\n"
            f"🏛️ العاصمة: {_signed(diff['capital_delta'])}\n"
            f"🏅 الإنجازات: {_signed(diff['achievement_stars_delta'])}\n\n"
            f"👑 <b>ترقيات الأبطال:</b>\n" + "\n".join(hero_lines) + "\n\n"
            f"🗡️ <b>ترقيات الجنود:</b>\n" + "\n".join(troop_lines)
        )
    return clamp_text(
        f"📈 <b>Progress Tracking — [API]</b>\n"
        f"{esc(p.name)} (<code>{esc(p.tag)}</code>)\n"
        f"🕒 Compared to snapshot: <code>{dt_str}</code>\n\n"
        f"🏰 TH: {_signed(diff['th_delta'])} | ⭐ XP: {_signed(diff['exp_delta'])}\n"
        f"🏆 Trophies: {_signed(diff['trophies_delta'])}\n"
        f"⚔️ War Stars: {_signed(diff['war_stars_delta'])}\n"
        f"🗡️ Attack Wins: {_signed(diff['attack_wins_delta'])}\n"
        f"🤝 Donations: {_signed(diff['donations_delta'])}\n"
        f"🏛️ Capital: {_signed(diff['capital_delta'])}\n"
        f"🏅 Achievement Stars: {_signed(diff['achievement_stars_delta'])}\n\n"
        f"👑 <b>Hero Upgrades:</b>\n" + "\n".join(hero_lines) + "\n\n"
        f"🗡️ <b>Troop Upgrades:</b>\n" + "\n".join(troop_lines)
    )


def format_current_war(war: dict[str, Any], lang: str = "ar") -> str:
    state = war.get("state", "unknown")
    if state == "notInWar":
        return "🕊️ الكلان ليس في حرب حالياً. <code>[API]</code>" if lang == "ar" else "🕊️ This clan is not currently in a war. <code>[API]</code>"
    clan = war.get("clan") or {}
    opp = war.get("opponent") or {}
    team_size = war.get("teamSize", 0)
    end_t = format_remaining_time(war.get("endTime") or war.get("startTime"), lang)
    state_map = {
        "preparation": ("يوم التحضير", "Preparation Day"),
        "inWar": ("يوم المعركة 🔥", "Battle Day 🔥"),
        "warEnded": ("انتهت الحرب", "War Ended"),
    }
    st_lbl = state_map.get(state, (state, state))[0 if lang == "ar" else 1]

    if lang == "ar":
        return clamp_text(
            f"⚔️ <b>الحرب الحالية — [API]</b>\n"
            f"الحالة: <b>{st_lbl}</b> | الحجم: {team_size}×{team_size}\n"
            f"⏱️ الوقت المتبقي: <b>{end_t}</b>\n\n"
            f"🛡️ <b>{esc(clan.get('name'))}</b> ({esc(clan.get('tag'))})\n"
            f"   ⭐ {clan.get('stars', 0)} | 💥 {clan.get('destructionPercentage', 0):.2f}% | 🗡️ {clan.get('attacks', 0)}\n\n"
            f"🆚 <b>{esc(opp.get('name'))}</b> ({esc(opp.get('tag'))})\n"
            f"   ⭐ {opp.get('stars', 0)} | 💥 {opp.get('destructionPercentage', 0):.2f}% | 🗡️ {opp.get('attacks', 0)}"
        )
    return clamp_text(
        f"⚔️ <b>Current Clan War — [API]</b>\n"
        f"State: <b>{st_lbl}</b> | Size: {team_size}v{team_size}\n"
        f"⏱️ Time remaining: <b>{end_t}</b>\n\n"
        f"🛡️ <b>{esc(clan.get('name'))}</b> ({esc(clan.get('tag'))})\n"
        f"   ⭐ {clan.get('stars', 0)} | 💥 {clan.get('destructionPercentage', 0):.2f}% | 🗡️ {clan.get('attacks', 0)}\n\n"
        f"🆚 <b>{esc(opp.get('name'))}</b> ({esc(opp.get('tag'))})\n"
        f"   ⭐ {opp.get('stars', 0)} | 💥 {opp.get('destructionPercentage', 0):.2f}% | 🗡️ {opp.get('attacks', 0)}"
    )


def format_war_log(items: list[dict[str, Any]], clan_tag: str, lang: str = "ar") -> str:
    if not items:
        return "📭 لا توجد سجلات حروب متاحة." if lang == "ar" else "📭 No war log entries available."
    wins = sum(1 for w in items if w.get("result") == "win")
    losses = sum(1 for w in items if w.get("result") == "lose")
    ties = sum(1 for w in items if w.get("result") == "tie")
    lines = []
    for w in items[:10]:
        res = w.get("result")
        icon = "🟢" if res == "win" else ("🔴" if res == "lose" else "🟡")
        c = w.get("clan") or {}
        o = w.get("opponent") or {}
        sz = w.get("teamSize", 0)
        lines.append(
            f"{icon} {sz}v{sz} | ⭐ {c.get('stars',0)}-{o.get('stars',0)} "
            f"({c.get('destructionPercentage',0):.1f}%) vs {esc(o.get('name', '?'))}"
        )
    header = (
        f"📜 <b>سجل الحروب — [API]</b> (<code>{esc(clan_tag)}</code>)\n"
        f"النتائج الأخيرة: 🟢 {wins} | 🔴 {losses} | 🟡 {ties}\n\n"
        if lang == "ar"
        else f"📜 <b>War History — [API]</b> (<code>{esc(clan_tag)}</code>)\n"
        f"Recent: 🟢 {wins}W | 🔴 {losses}L | 🟡 {ties}T\n\n"
    )
    return clamp_text(header + "\n".join(lines))


def format_capital_raids(items: list[dict[str, Any]], clan_tag: str, lang: str = "ar") -> str:
    if not items:
        return "📭 لا توجد غارات عاصمة متاحة." if lang == "ar" else "📭 No Capital Raid data available."
    latest = items[0]
    members = sorted(
        latest.get("members") or [],
        key=lambda m: int(m.get("capitalResourcesLooted", 0) or 0),
        reverse=True,
    )
    top_lines = [
        f"  {i}. {esc(m.get('name'))}: {int(m.get('capitalResourcesLooted',0)):,} ({m.get('attacks',0)}/{m.get('attackLimit',5)+m.get('bonusAttackLimit',0)})"
        for i, m in enumerate(members[:8], start=1)
    ]
    if lang == "ar":
        return clamp_text(
            f"🏛️ <b>غارات عاصمة الكلان — [API]</b> (<code>{esc(clan_tag)}</code>)\n\n"
            f"💰 <b>مجموع الغنائم:</b> {latest.get('capitalTotalLoot', 0):,}\n"
            f"⚔️ <b>الهجمات:</b> {latest.get('totalAttacks', 0)} | 🏚️ <b>المناطق المدمرة:</b> {latest.get('enemyDistrictsDestroyed', 0)}\n"
            f"🏅 <b>ميداليات الهجوم/الدفاع:</b> {latest.get('offensiveReward', 0)} / {latest.get('defensiveReward', 0)}\n\n"
            f"🏆 <b>أفضل المساهمين:</b>\n" + ("\n".join(top_lines) or "  —")
        )
    return clamp_text(
        f"🏛️ <b>Clan Capital Raids — [API]</b> (<code>{esc(clan_tag)}</code>)\n\n"
        f"💰 <b>Total Loot:</b> {latest.get('capitalTotalLoot', 0):,}\n"
        f"⚔️ <b>Attacks:</b> {latest.get('totalAttacks', 0)} | 🏚️ <b>Districts Destroyed:</b> {latest.get('enemyDistrictsDestroyed', 0)}\n"
        f"🏅 <b>Offensive/Defensive Medals:</b> {latest.get('offensiveReward', 0)} / {latest.get('defensiveReward', 0)}\n\n"
        f"🏆 <b>Top Contributors:</b>\n" + ("\n".join(top_lines) or "  —")
    )


def format_rankings(items: list[dict[str, Any]], kind: str, location_id: str, lang: str = "ar") -> str:
    titles = {
        "players": ("🏆 أفضل اللاعبين", "🏆 Best Players"),
        "clans": ("🏰 أفضل الكلانات", "🏰 Best Clans"),
        "bb_players": ("🌙 أفضل لاعبي البيت الليلي", "🌙 Best Builder Base Players"),
        "capitals": ("🏛️ أفضل عواصم الكلانات", "🏛️ Best Clan Capitals"),
    }
    title = titles.get(kind, titles["players"])[0 if lang == "ar" else 1]
    lines = []
    for idx, it in enumerate(items[:15], start=1):
        rank = it.get("rank", idx)
        name = esc(it.get("name", "?"))
        tag = esc(it.get("tag", ""))
        score = (
            it.get("trophies")
            or it.get("builderBaseTrophies")
            or it.get("clanPoints")
            or it.get("clanCapitalPoints")
            or 0
        )
        lines.append(f"{rank}. <b>{name}</b> (<code>{tag}</code>) — {score:,}")
    return clamp_text(f"{title} — [API]\n🌍 <code>{esc(location_id)}</code>\n\n" + ("\n".join(lines) or "—"))


def format_clan_leader_dashboard(clan: dict[str, Any], members: list[dict[str, Any]], lang: str = "ar") -> str:
    top_donors = sorted(members, key=lambda m: int(m.get("donations", 0) or 0), reverse=True)[:5]
    donor_lines = [
        f"  • {esc(m.get('name'))}: {m.get('donations', 0):,} ↑ / {m.get('donationsReceived', 0):,} ↓"
        for m in top_donors
    ]
    zero_donors = sum(1 for m in members if int(m.get("donations", 0) or 0) == 0)
    if lang == "ar":
        return clamp_text(
            f"👑 <b>لوحة أدوات القادة — [API]</b>\n"
            f"🏰 <b>{esc(clan.get('name'))}</b> (<code>{esc(clan.get('tag'))}</code>)\n"
            f"📊 المستوى: {clan.get('clanLevel', 0)} | الأعضاء: {len(members)}/50\n"
            f"🏆 النقاط: {clan.get('clanPoints', 0):,} | سلسلة الفوز: {clan.get('warWinStreak', 0)}\n"
            f"⚔️ الانتصارات: {clan.get('warWins', 0)} | الخسائر: {clan.get('warLosses', 0)}\n"
            f"🔒 سجل الحروب: {'مفتوح' if clan.get('isWarLogPublic') else 'خاص'}\n"
            f"⚠️ أعضاء بتبرع 0 حالياً: <b>{zero_donors}</b>\n\n"
            f"🤝 <b>أكثر المتبرعين:</b>\n" + ("\n".join(donor_lines) or "  —") + "\n\n"
            f"<i>تمت مزامنة أسماء الأعضاء في فهرس البحث المحلي.</i>"
        )
    return clamp_text(
        f"👑 <b>Leader Tools Dashboard — [API]</b>\n"
        f"🏰 <b>{esc(clan.get('name'))}</b> (<code>{esc(clan.get('tag'))}</code>)\n"
        f"📊 Level: {clan.get('clanLevel', 0)} | Members: {len(members)}/50\n"
        f"🏆 Points: {clan.get('clanPoints', 0):,} | Win Streak: {clan.get('warWinStreak', 0)}\n"
        f"⚔️ Wins: {clan.get('warWins', 0)} | Losses: {clan.get('warLosses', 0)}\n"
        f"🔒 War Log: {'Public' if clan.get('isWarLogPublic') else 'Private'}\n"
        f"⚠️ Members at 0 donations: <b>{zero_donors}</b>\n\n"
        f"🤝 <b>Top Donors:</b>\n" + ("\n".join(donor_lines) or "  —") + "\n\n"
        f"<i>Clan members have been synced into the local player-name search index.</i>"
    )


def format_goal_line(g: Any) -> str:
    prio = {1: "🔴", 2: "🟡", 3: "🟢"}.get(g.priority, "🟡")
    bar = progress_bar(g.current_value, g.target_value, width=8)
    status = "✅" if g.status == "completed" else prio
    return f"{status} <b>{esc(g.title)}</b> [{esc(g.category)}]\n   {bar} ({g.current_value:,}/{g.target_value:,})"
