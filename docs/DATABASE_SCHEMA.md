# Database Schema Design (PostgreSQL + SQLAlchemy 2.0 Async)

All timestamps are timezone-aware UTC (`TIMESTAMPTZ`).

## Entity Relationship Overview

```mermaid
erDiagram
    users ||--o{ player_accounts : owns
    users ||--o{ monitored_targets : tracks
    users ||--o{ development_goals : sets
    users ||--o{ development_plans : creates
    users ||--o{ manual_builder_slots : logs
    users ||--o{ village_manual_entries : enters
    users ||--o{ user_subscriptions : has
    users ||--o{ service_orders : requests
    player_accounts ||--o{ player_snapshots : records
    player_accounts ||--o{ development_goals : targets
    player_accounts ||--o{ development_plans : targets
    player_accounts ||--o{ manual_builder_slots : targets
    player_accounts ||--o{ village_manual_entries : targets
    services_catalog ||--o{ service_orders : fulfills
    monitored_targets ||--o{ notification_logs : emits
```

## Tables

| Table | Purpose | Key Indexes / Constraints |
|---|---|---|
| `users` | Telegram users, language (`ar`/`en`), default location ID, active account tag, notification preferences, ban flag, role | PK `id`, UNIQUE `telegram_id` |
| `player_accounts` | Multi-account links per user (tag, alias, cached name/clan, verified flag, primary flag) | UNIQUE `(user_id, player_tag)`, INDEX `player_tag` |
| `indexed_players` | Public player directory used for local name search (populated from profiles, registrations & clan syncs) | UNIQUE `player_tag`, INDEX `name_lower`, INDEX `clan_tag` |
| `player_snapshots` | Historical snapshots of player stats & hero/troop/spell levels for progress diffs | INDEX `(player_tag, captured_at)` |
| `clan_snapshots` | Historical snapshots of clan stats, war log status & capital raids | INDEX `(clan_tag, captured_at)` |
| `village_manual_entries` | User-entered village data `[USER]` (buildings, wall counts, resources, confirmed creation date) | INDEX `(user_id, player_tag, category)` |
| `manual_builder_slots` | User-entered builder status & finish times `[USER]` (not available from official API) | INDEX `(user_id, player_tag)` |
| `development_goals` | Smart upgrade/hero/wall/resource goals with priority, target, current value, deadline | INDEX `(user_id, player_tag, status)` |
| `development_plans` | Daily and weekly development plan items with completion state and reminder schedule | INDEX `(user_id, plan_type, is_completed)` |
| `monitored_targets` | Player/clan/war/trophy monitoring rules with custom interval (minutes) and last state hash | UNIQUE `(user_id, target_type, target_tag)` |
| `notification_logs` | Sent alerts & reminder audit trail (prevents duplicate alerts) | INDEX `(user_id, sent_at)` |
| `services_catalog` | Services Store items (Arabic & English title/desc, price, currency, active flag, sort order) | INDEX `is_active` |
| `service_orders` | User inquiries/orders for Services Store items | INDEX `(user_id, status)` |
| `user_subscriptions` | Subscription plans (`free`, `pro`, `clan_leader`, `vip`), quotas, expiration | INDEX `(user_id, is_active)` |
| `api_usage_logs` | CoC API request telemetry (endpoint group, status code, cache hit, latency ms) | INDEX `(created_at, status_code)` |
| `error_logs` | Application & handler error logs for admin panel diagnostics | INDEX `created_at` |
| `broadcast_logs` | Admin broadcast history (recipients, succeeded, failed) | INDEX `created_at` |
