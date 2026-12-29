# Clash of Clans Advanced Telegram Bot — Architecture & API Research

## 1. Official Clash of Clans API Research

Base URL: `https://api.clashofclans.com/v1`  
Authentication: `Authorization: Bearer <COC_API_TOKEN>` (IP-whitelisted key from https://developer.clashofclans.com/)

### Supported Official Endpoints Used by This Bot

| Category | Method & Path | Usage in Bot | Cache TTL |
|---|---|---|---|
| Players | `GET /players/{playerTag}` | Profile analysis, heroes, troops, spells, equipment, pets, achievements, Builder Base, snapshots | 180s |
| Players | `POST /players/{playerTag}/verifytoken` | Optional one-time ownership verification (token never stored) | None |
| Clans | `GET /clans` | Clan search (also assists player-name lookup flow) | 300s |
| Clans | `GET /clans/{clanTag}` | Clan profile, Leader Tools, Best Clans | 300s |
| Clans | `GET /clans/{clanTag}/members` | Member list, Leader Tools, player name index sync | 180s |
| Wars | `GET /clans/{clanTag}/currentwar` | Current Clan War & war status monitoring | 60s |
| Wars | `GET /clans/{clanTag}/warlog` | War History (handles private warlog `403` cleanly) | 600s |
| CWL | `GET /clans/{clanTag}/currentwar/leaguegroup` | Current CWL group overview | 120s |
| CWL | `GET /clanwarleagues/wars/{warTag}` | Individual CWL round war details | 60s |
| Capital | `GET /clans/{clanTag}/capitalraidseasons` | Clan Capital Raids & weekend summary | 600s |
| Rankings | `GET /locations` | Global & country selector | 86400s |
| Rankings | `GET /locations/{id}/rankings/players` | Best Players (global/local) | 600s |
| Rankings | `GET /locations/{id}/rankings/clans` | Best Clans (global/local) | 600s |
| Rankings | `GET /locations/{id}/rankings/players-builder-base` | Builder Base player rankings | 600s |
| Rankings | `GET /locations/{id}/rankings/clans-builder-base` | Builder Base clan rankings | 600s |
| Rankings | `GET /locations/{id}/rankings/capitals` | Clan Capital rankings | 600s |
| Leagues | `GET /leagues`, `GET /warleagues`, `GET /builderbaseleagues`, `GET /capitalleagues` | League metadata | 86400s |
| Seasons | `GET /goldpass/seasons/current` | Current Gold Pass dates | 3600s |
| Labels | `GET /labels/players`, `GET /labels/clans` | Official labels reference | 86400s |

### Official API Limitations & Transparency Policy

The bot strictly respects Supercell's official API and Terms of Service:

1. **No official "Search Players by Name" endpoint**:
   - Section 17 searches our **local PostgreSQL player index** (registered accounts, previously analyzed players, synced clan members) and provides an interactive **Clan Search → Browse Members** workflow via `GET /clans?name=...`.
2. **No private live village data in the official API**:
   - Exact gold/elixir/dark elixir/ore balances, active building upgrade timers, free/busy builder status, traps/building layout coordinates, and exact account creation date are **not** exposed by the API.
3. **Clear Data-Source Badges** in every report:
   - `[API]` — Fetched directly from the official Clash of Clans API.
   - `[EST]` — Calculated estimate (e.g., Account Age estimation, rush/progress heuristic).
   - `[USER]` — Manually entered by the user (e.g., builder slots, wall goals, resource targets, custom plans, confirmed creation date).
4. **Prohibited Features Excluded**:
   - No automated taps/gameplay, no credential/Supercell ID/email collection, no anti-cheat bypasses, no undocumented private endpoints.

### HTTP Error Handling & Resilience

- `400`: Invalid tag or query parameters (localized user message).
- `403`: Distinguishes private war log vs. invalid API token / unwhitelisted IP.
- `404`: Player/clan/war not found.
- `429`: Rate limit reached — honors `Retry-After` header with bounded exponential backoff and serves stale Redis cache if available.
- `503`: Clash of Clans maintenance mode — notifies user politely with cached fallback when present.
- All requests are logged in `api_usage_logs` and errors in `error_logs` for the Admin Panel.

## 2. Layered Modular Architecture

```text
app/
├── main.py                    # Bot entry point (polling / graceful shutdown)
├── config.py                  # Pydantic v2 settings (.env)
├── core/
│   ├── constants.py           # Menu IDs, callbacks, defaults, emoji badges
│   ├── security.py            # Tag normalization, validation, HTML escaping, masking
│   ├── exceptions.py          # Domain & CoC API exceptions
│   └── logging.py             # Structured logging
├── i18n/
│   ├── translator.py          # Arabic-first / English translation engine
│   ├── ar.py                  # Arabic strings (default)
│   └── en.py                  # English strings
├── db/
│   ├── base.py                # SQLAlchemy 2.0 DeclarativeBase
│   ├── session.py             # Async engine & session factory
│   ├── models.py              # All PostgreSQL ORM models
│   └── repositories/          # Clean data access repositories
├── cache/
│   └── redis_client.py        # Async Redis cache + rate limiter + stale fallback
├── services/
│   ├── coc_api/
│   │   ├── client.py          # Async httpx CoC API client + caching + retries
│   │   └── models.py          # Lightweight typed parsers for API payloads
│   ├── analytics.py           # Player report, rush score, account age estimate, comparison, diffs
│   ├── village_service.py     # Manual village records & optional JSON export parser
│   ├── development_service.py # Smart goals, walls, builders, daily/weekly plans
│   ├── monitoring_service.py  # Trackers, diff detection, notifications
│   ├── player_index.py        # Local player-name index + clan sync
│   └── admin_service.py       # Stats, logs, subscriptions, services catalog, broadcast
├── scheduler/
│   └── jobs.py                # APScheduler background monitoring & reminders
└── bot/
    ├── states.py              # Aiogram FSM state groups
    ├── middlewares/           # DB session, user upsert/i18n, error/ban guard, throttling
    ├── keyboards/             # Main menu (18 sections), common nav, per-module inline keyboards
    ├── formatters/            # Arabic/English HTML report formatters (with API/EST/USER labels)
    └── handlers/              # Modular Aiogram 3 routers for every section
```

## 3. Telegram Navigation System

Every screen includes organized inline buttons plus consistent **Back (`🔙`)** and **Home (`🏠`)** navigation.

### 18 Main Menu Sections

1. `My Accounts` (`acc:menu`) — Multi-account list, add tag, switch active, optional API token verification, delete.
2. `Leader Tools` (`lead:menu`) — Clan dashboard, roster, donation audit, war participation, sync members to search index.
3. `Player & Profile Analysis` (`player:menu`) — Full official report for active account or entered tag.
4. `Bot Monitoring` (`mon:menu`) — Track players/clans/wars/trophies, custom intervals, notification preferences.
5. `Best Players` (`rank:players`) — Global & local player leaderboards with pagination.
6. `Best Clans` (`rank:clans`) — Global & local clan leaderboards with pagination.
7. `Builder Base` (`bb:menu`) — BH stats, troops, battle machine/copter, BB rankings.
8. `Village Inspection` (`vil:menu`) — Official TH/army summary + manual buildings/walls/builders & optional village JSON export summary.
9. `Account Age` (`age:menu`) — Estimated age report `[EST]` with methodology + manual confirmed date `[USER]`.
10. `Player Comparison` (`cmp:menu`) — Side-by-side comparison between registered accounts or any two tags.
11. `Progress Tracking` (`prog:menu`) — Historical snapshots, diffs (TH, trophies, war stars, heroes, donations, lab).
12. `Heroes & Army` (`army:menu`) — Heroes, Hero Equipment, Pets, Home Troops, Builder Troops, Spells, Siege Machines.
13. `Achievements` (`ach:menu`) — Categorized achievements with progress bars and completion ratios.
14. `Current Clan War` (`war:current`) — Live war state, scores, destruction %, time left, missing attacks, CWL group.
15. `War History` (`war:log`) — Recent war log entries, win/loss/tie record, stats.
16. `Clan Capital Raids` (`cap:menu`) — Latest raid weekend, medals, attacks, top contributors.
17. `Search by Player Name` (`search:menu`) — Local DB name search + Clan name search → member picker.
18. `Services Store` (`store:menu`) — Admin-managed services & subscription plans catalog with inquiry/order requests.

### Additional Global Controls

- `🛠️ Development Manager` (`dev:menu`) — Goals, upgrades, builder slots `[USER]`, walls, resource goals, daily/weekly plans, reminders.
- `🌐 Language` (`settings:lang`) — Instant toggle between Arabic (`ar`, default) and English (`en`).
- `⚙️ Settings` (`settings:menu`) — Default country/location, active clan, notification quiet/frequency preferences.
- `👑 Admin Panel` (`admin:menu`) — Visible only to `ADMIN_IDS` (user management, stats, API usage, error logs, broadcast, subscriptions, services).
