from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class UnitLevel:
    name: str
    level: int
    max_level: int
    village: str = "home"
    super_troop_is_active: bool = False


@dataclass(slots=True)
class AchievementStat:
    name: str
    stars: int
    value: int
    target: int
    info: str
    completion_info: str | None = None
    village: str = "home"


@dataclass(slots=True)
class PlayerSummary:
    tag: str
    name: str
    town_hall_level: int
    town_hall_weapon_level: int | None
    exp_level: int
    trophies: int
    best_trophies: int
    war_stars: int
    attack_wins: int
    defense_wins: int
    builder_hall_level: int | None
    builder_base_trophies: int | None
    best_builder_base_trophies: int | None
    donations: int
    donations_received: int
    clan_capital_contributions: int
    role: str | None
    war_preference: str | None
    clan_tag: str | None
    clan_name: str | None
    clan_level: int | None
    league_name: str | None
    builder_league_name: str | None
    heroes: list[UnitLevel] = field(default_factory=list)
    hero_equipment: list[UnitLevel] = field(default_factory=list)
    troops: list[UnitLevel] = field(default_factory=list)
    spells: list[UnitLevel] = field(default_factory=list)
    achievements: list[AchievementStat] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "PlayerSummary":
        clan = data.get("clan") or {}
        # Support both classic `league` and newer `leagueTier` field
        league = data.get("league") or data.get("leagueTier") or {}
        bb_league = data.get("builderBaseLeague") or {}

        def _parse_units(items: list[dict[str, Any]] | None) -> list[UnitLevel]:
            out: list[UnitLevel] = []
            for item in items or []:
                out.append(
                    UnitLevel(
                        name=str(item.get("name", "?")),
                        level=int(item.get("level", 0) or 0),
                        max_level=int(item.get("maxLevel", 0) or 0),
                        village=str(item.get("village", "home")),
                        super_troop_is_active=bool(item.get("superTroopIsActive", False)),
                    )
                )
            return out

        achievements = [
            AchievementStat(
                name=str(a.get("name", "?")),
                stars=int(a.get("stars", 0) or 0),
                value=int(a.get("value", 0) or 0),
                target=int(a.get("target", 0) or 0),
                info=str(a.get("info", "")),
                completion_info=a.get("completionInfo"),
                village=str(a.get("village", "home")),
            )
            for a in (data.get("achievements") or [])
        ]

        return cls(
            tag=str(data.get("tag", "")),
            name=str(data.get("name", "Unknown")),
            town_hall_level=int(data.get("townHallLevel", 0) or 0),
            town_hall_weapon_level=data.get("townHallWeaponLevel"),
            exp_level=int(data.get("expLevel", 0) or 0),
            trophies=int(data.get("trophies", 0) or 0),
            best_trophies=int(data.get("bestTrophies", 0) or 0),
            war_stars=int(data.get("warStars", 0) or 0),
            attack_wins=int(data.get("attackWins", 0) or 0),
            defense_wins=int(data.get("defenseWins", 0) or 0),
            builder_hall_level=data.get("builderHallLevel"),
            builder_base_trophies=data.get("builderBaseTrophies"),
            best_builder_base_trophies=data.get("bestBuilderBaseTrophies"),
            donations=int(data.get("donations", 0) or 0),
            donations_received=int(data.get("donationsReceived", 0) or 0),
            clan_capital_contributions=int(data.get("clanCapitalContributions", 0) or 0),
            role=data.get("role"),
            war_preference=data.get("warPreference"),
            clan_tag=clan.get("tag"),
            clan_name=clan.get("name"),
            clan_level=clan.get("clanLevel"),
            league_name=league.get("name"),
            builder_league_name=bb_league.get("name"),
            heroes=_parse_units(data.get("heroes")),
            hero_equipment=_parse_units(data.get("heroEquipment")),
            troops=_parse_units(data.get("troops")),
            spells=_parse_units(data.get("spells")),
            achievements=achievements,
            raw=data,
        )

    @property
    def home_heroes(self) -> list[UnitLevel]:
        return [h for h in self.heroes if h.village == "home"]

    @property
    def builder_heroes(self) -> list[UnitLevel]:
        return [h for h in self.heroes if h.village == "builderBase"]

    @property
    def home_troops(self) -> list[UnitLevel]:
        return [t for t in self.troops if t.village == "home"]

    @property
    def builder_troops(self) -> list[UnitLevel]:
        return [t for t in self.troops if t.village == "builderBase"]

    @property
    def hero_levels_map(self) -> dict[str, int]:
        return {h.name: h.level for h in self.heroes}

    @property
    def troop_levels_map(self) -> dict[str, int]:
        return {f"{t.village}:{t.name}": t.level for t in self.troops}

    @property
    def spell_levels_map(self) -> dict[str, int]:
        return {s.name: s.level for s in self.spells}

    @property
    def total_achievement_stars(self) -> tuple[int, int]:
        earned = sum(a.stars for a in self.achievements)
        maximum = len(self.achievements) * 3
        return earned, maximum

    def get_achievement(self, name: str) -> AchievementStat | None:
        target_lower = name.lower()
        for ach in self.achievements:
            if ach.name.lower() == target_lower:
                return ach
        return None
