from __future__ import annotations

MESSAGES_EN: dict[str, str] = {
    # Navigation
    "btn_back": "🔙 Back",
    "btn_home": "🏠 Home",
    "btn_cancel": "❌ Cancel",
    "btn_refresh": "🔄 Refresh",
    "btn_prev": "◀️ Prev",
    "btn_next": "Next ▶️",
    "btn_lang_toggle": "🌐 العربية",
    "btn_settings": "⚙️ Settings",
    "btn_dev_manager": "🛠️ Dev Manager",
    "btn_admin": "👑 Admin Panel",

    # Welcome / Home
    "home_title": (
        "⚔️ <b>Welcome to the Advanced Clash of Clans Bot</b>\n\n"
        "Your complete hub for multi-account management, village analytics, clan & war monitoring, and smart development planning.\n\n"
        "👤 <b>Active Account:</b> {active_account}\n"
        "🌍 <b>Region:</b> {location_name} | 🗣️ <b>Language:</b> English\n\n"
        "<i>Data transparency policy:</i>\n"
        "• <code>[API]</code> Official Supercell API data\n"
        "• <code>[EST]</code> Calculated estimate (not official)\n"
        "• <code>[USER]</code> Manually entered by you"
    ),
    "no_active_account": "None (add one under 'My Accounts')",

    # 18 Main Menu Sections
    "menu_1_accounts": "1️⃣ My Accounts",
    "menu_2_leader": "2️⃣ Leader Tools",
    "menu_3_player": "3️⃣ Player Analysis",
    "menu_4_monitoring": "4️⃣ Monitoring",
    "menu_5_best_players": "5️⃣ Best Players",
    "menu_6_best_clans": "6️⃣ Best Clans",
    "menu_7_builder_base": "7️⃣ Builder Base",
    "menu_8_village": "8️⃣ Village Inspection",
    "menu_9_account_age": "9️⃣ Account Age",
    "menu_10_compare": "🔟 Player Compare",
    "menu_11_progress": "1️⃣1️⃣ Progress Track",
    "menu_12_heroes_army": "1️⃣2️⃣ Heroes & Army",
    "menu_13_achievements": "1️⃣3️⃣ Achievements",
    "menu_14_current_war": "1️⃣4️⃣ Current War",
    "menu_15_war_log": "1️⃣5️⃣ War History",
    "menu_16_capital": "1️⃣6️⃣ Capital Raids",
    "menu_17_search_name": "1️⃣7️⃣ Search by Name",
    "menu_18_store": "1️⃣8️⃣ Services Store",

    # Common prompts & errors
    "prompt_player_tag": "📩 Send the player tag (e.g., <code>#2PP</code> or <code>2PP</code>):",
    "prompt_clan_tag": "🏰 Send the clan tag (e.g., <code>#2PP</code> or <code>2PP</code>):",
    "prompt_cancelled": "✅ Action cancelled.",
    "err_invalid_tag": "⚠️ Invalid tag. Use valid Clash of Clans tag characters (e.g. <code>#2PP</code>).",
    "err_not_found": "🔍 Player or clan was not found on the official API.",
    "err_forbidden": (
        "🚫 Access denied by the official API (403).\n"
        "Verify your <code>COC_API_TOKEN</code> and whitelisted server IP on the Supercell developer portal, "
        "or the clan's war log may be private."
    ),
    "err_private_warlog": "🔒 This clan's war log is set to <b>private</b> and unavailable via the official API.",
    "err_rate_limit": "⏳ API rate limit reached (429). Please retry shortly.",
    "err_maintenance": "🛠️ Clash of Clans servers are currently in maintenance (503). Please try again later.",
    "err_not_configured": (
        "⚙️ <code>COC_API_TOKEN</code> is not configured yet.\n"
        "Add your official token from <code>developer.clashofclans.com</code> to <code>.env</code>."
    ),
    "err_generic": "⚠️ An unexpected error occurred. It has been logged for administrators.",
    "err_banned": "🚫 Your access to this bot has been suspended by an administrator.",
    "err_quota": "⚠️ You reached the limit for your current plan ({limit}).",
    "cache_notice": "\n<i>(Cached fallback shown due to temporary API issue)</i>",
    "lang_switched": "✅ Language switched to <b>English</b>.",
    "settings_title": (
        "⚙️ <b>Account Settings</b>\n\n"
        "• <b>Language:</b> {lang}\n"
        "• <b>Default leaderboard region:</b> {location}\n"
        "• <b>Current plan:</b> {plan}\n"
        "• <b>Notifications:</b> {notif_status}"
    ),
    "notif_on": "🔔 Enabled",
    "notif_off": "🔕 Muted",
    "saved": "✅ Saved successfully.",
    "deleted": "🗑️ Deleted.",
    "need_account_first": "ℹ️ You don't have an active account yet. Add one under 'My Accounts' or enter a tag directly.",
    "need_clan_first": "ℹ️ Active account is not in a clan. You can enter a clan tag manually.",
    "loading": "⏳ Fetching official API data...",
    "unauthorized": "⛔ This section is restricted to bot administrators.",
}
