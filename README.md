# ⚔️ Advanced Clash of Clans Telegram Bot

بوت تليجرام احترافي ومتكامل لإدارة حسابات كلاش أوف كلانس، تحليل القرى، مراقبة الكلانات والحروب، وتخطيط التطوير الذكي.  
A production-grade, **Arabic-first** (Arabic & English) Clash of Clans Telegram Bot built with **Python 3.12**, **Aiogram 3**, **Official Clash of Clans API**, **PostgreSQL**, **Redis**, and **APScheduler**.

---

## ✨ Features / المميزات (18 Main Menu Sections + Dev Manager + Admin Panel)

1. **My Accounts (`حساباتي`)** — Multi-account registration, quick switching, optional official one-time `verifytoken` ownership verification (never stored).
2. **Leader Tools (`أدوات القادة`)** — Clan dashboard, war streak/log visibility, top donors, 0-donation audit, automatic member sync to local search index.
3. **Player & Profile Analysis (`تحليل اللاعب`)** — Complete official `[API]` report (TH, XP, Trophies, Best, League/LeagueTier, Clan, Heroes, War Stars, Donations, Capital Contributions, Achievements, Builder Base).
4. **Bot Monitoring (`المراقبة`)** — Scheduled tracking for players, clans, war state transitions, and trophy deltas with customizable intervals.
5. **Best Players (`أفضل اللاعبين`)** — Global & country leaderboards.
6. **Best Clans (`أفضل الكلانات`)** — Global & country clan leaderboards.
7. **Builder Base (`البيت الليلي`)** — BH stats, leagues, Battle Machine/Copter, Builder troops & rankings.
8. **Village Inspection (`فحص القرية`)** — Clear separation between official `[API]` stats, manual `[USER]` entries (buildings, walls, resources, builders), and optional read-only in-game JSON export summary.
9. **Account Age (`عمر الحساب`)** — Transparent `[EST]` estimation with methodology & confidence level + optional manual confirmed creation date `[USER]`.
10. **Player Comparison (`مقارنة لاعبين`)** — Side-by-side comparison of any two tags or registered accounts.
11. **Progress Tracking (`تتبع التقدم`)** — Historical snapshots and level/trophy/hero/troop diffs.
12. **Heroes & Army (`الأبطال والجيش`)** — Heroes, Hero Equipment, Home Troops, Spells & completion ratios.
13. **Achievements (`الإنجازات`)** — Star progress & targets.
14. **Current Clan War (`الحرب الحالية`)** — Live state, stars, destruction %, attacks & remaining time.
15. **War History (`سجل الحروب`)** — Recent wins/losses/ties (cleanly handles private war logs).
16. **Clan Capital Raids (`عاصمة الكلان`)** — Latest raid weekend loot, medals, districts destroyed & top contributors.
17. **Search by Player Name (`بحث بالاسم`)** — Local PostgreSQL index search + official Clan Name search → member picker.
18. **Services Store (`متجر الخدمات`)** — Admin-managed Arabic/English catalog & order requests.
- **Smart Development Manager (`مدير التطوير`)** — Goals with priorities, walls/resources/hero tracking, manual builder slots & reminders, daily & weekly plans.
- **Autonomous AI Village Manager (`🤖 المدير الذكي`)** — Bilingual natural-language directives, dynamic priority queue, attack strategy recommendations from real `[API]` units, scheduled daily reports, and honest separation of `AUTO_VERIFIED` vs `BLOCKED_UNSUPPORTED` in-game actions (`/start_auto`, `/stop_auto`, `/pause`, `/resume`, `/status`, `/priorities`, `/daily_report`). See [docs/GAMEPLAY_INTEGRATION_AUDIT.md](docs/GAMEPLAY_INTEGRATION_AUDIT.md).
- **Admin Panel (`لوحة الإدارة`)** — User management, ban/unban, bot stats, API usage & cache hit rate, error logs, broadcast messages, subscriptions, and service catalog management.

---

## 🔒 Data Transparency & Official API Policy

- Uses **only** the official Clash of Clans API (`https://api.clashofclans.com/v1`).
- Every report explicitly distinguishes:
  - `[API]` Official Supercell API data.
  - `[EST]` Calculated estimates (e.g., Account Age, hero balance indicator).
  - `[USER]` Manually entered data (builder slots, wall/resource goals, confirmed dates, optional village export JSON summary).
- **No** passwords, emails, Supercell ID logins, automated gameplay, or anti-cheat bypasses.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) for full details.

---

## 🚀 Quick Start (Docker Compose)

```bash
cp .env.example .env
# Edit .env and set BOT_TOKEN, ADMIN_IDS, and COC_API_TOKEN (IP-whitelisted at developer.clashofclans.com)
docker compose up -d --build
```

## 💻 Local Development & Tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

> ⚠️ **Security Note:** Never commit `.env` or real Telegram/CoC API tokens to Git. If a token is ever pasted in chat or committed, revoke and regenerate it immediately via `@BotFather` or the Supercell Developer Portal.
