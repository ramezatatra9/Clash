from __future__ import annotations

# Official Clash of Clans API valid tag characters (0 is replaced by O in normalization)
VALID_TAG_CHARS = frozenset("0289PYLQGRJCUV")

# Data provenance badges required by policy
BADGE_API = "API"
BADGE_EST = "EST"
BADGE_USER = "USER"

# Cache TTLs (seconds)
TTL_PLAYER = 180
TTL_CLAN = 300
TTL_CLAN_MEMBERS = 180
TTL_CURRENT_WAR = 60
TTL_WAR_LOG = 600
TTL_CWL = 120
TTL_CAPITAL_RAIDS = 600
TTL_RANKINGS = 600
TTL_STATIC = 86400
TTL_GOLD_PASS = 3600

# Subscription plan limits
PLAN_LIMITS: dict[str, dict[str, int]] = {
    "free": {"max_accounts": 5, "max_monitors": 5, "min_interval_min": 15, "max_goals": 15},
    "pro": {"max_accounts": 15, "max_monitors": 20, "min_interval_min": 5, "max_goals": 50},
    "clan_leader": {"max_accounts": 25, "max_monitors": 40, "min_interval_min": 5, "max_goals": 100},
    "vip": {"max_accounts": 50, "max_monitors": 100, "min_interval_min": 1, "max_goals": 250},
}

# Popular CoC location IDs for quick selector
POPULAR_LOCATIONS: list[tuple[str, str, str]] = [
    ("global", "🌍 عالمي", "🌍 Global"),
    ("32000180", "🇵🇸 فلسطين", "🇵🇸 Palestine"),
    ("32000201", "🇸🇦 السعودية", "🇸🇦 Saudi Arabia"),
    ("32000075", "🇪🇬 مصر", "🇪🇬 Egypt"),
    ("32000121", "🇯🇴 الأردن", "🇯🇴 Jordan"),
    ("32000249", "🇦🇪 الإمارات", "🇦🇪 UAE"),
    ("32000116", "🇮🇶 العراق", "🇮🇶 Iraq"),
    ("32000161", "🇲🇦 المغرب", "🇲🇦 Morocco"),
    ("32000007", "🇩🇿 الجزائر", "🇩🇿 Algeria"),
    ("32000248", "🇺🇸 أمريكا", "🇺🇸 USA"),
    ("32000094", "🇩🇪 ألمانيا", "🇩🇪 Germany"),
    ("32000242", "🇹🇷 تركيا", "🇹🇷 Turkey"),
]

# Telegram safe message length
TELEGRAM_MAX_LEN = 4000

# Home Village / Builder Base known max-TH reference for estimation only (non-authoritative)
MAX_KNOWN_TOWN_HALL = 18
MAX_KNOWN_BUILDER_HALL = 10

# Common Hero names (for Arabic friendly display)
HERO_AR_NAMES: dict[str, str] = {
    "Barbarian King": "ملك البرابرة",
    "Archer Queen": "ملكة الرماة",
    "Grand Warden": "الآمر الكبير",
    "Royal Champion": "البطلة الملكية",
    "Minion Prince": "أمير المينيون",
    "Battle Machine": "آلة المعركة",
    "Battle Copter": "مروحية المعركة",
}
