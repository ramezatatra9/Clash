from __future__ import annotations

from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.core.constants import POPULAR_LOCATIONS
from app.db.models import DevelopmentGoal, DevelopmentPlan, MonitoredTarget, PlayerAccount, ServiceCatalogItem
from app.i18n import t


def nav_row(lang: str = "ar", *, back_cb: str = "home", include_home: bool = True) -> list[InlineKeyboardButton]:
    row = [InlineKeyboardButton(text=t("btn_back", lang), callback_data=back_cb)]
    if include_home and back_cb != "home":
        row.append(InlineKeyboardButton(text=t("btn_home", lang), callback_data="home"))
    return row


def back_home_kb(lang: str = "ar", *, back_cb: str = "home") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(*nav_row(lang, back_cb=back_cb, include_home=(back_cb != "home")))
    return builder.as_markup()


def cancel_kb(lang: str = "ar", *, back_cb: str = "home") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=t("btn_cancel", lang), callback_data=back_cb))
    return builder.as_markup()


def main_menu_kb(lang: str = "ar", *, is_admin: bool = False) -> InlineKeyboardMarkup:
    """Full 18-section interactive main menu + Dev Manager + Language + Settings + Admin."""
    b = InlineKeyboardBuilder()
    items = [
        (t("menu_1_accounts", lang), "acc:menu"),
        (t("menu_2_leader", lang), "lead:menu"),
        (t("menu_3_player", lang), "player:menu"),
        (t("menu_4_monitoring", lang), "mon:menu"),
        (t("menu_5_best_players", lang), "rank:players"),
        (t("menu_6_best_clans", lang), "rank:clans"),
        (t("menu_7_builder_base", lang), "bb:menu"),
        (t("menu_8_village", lang), "vil:menu"),
        (t("menu_9_account_age", lang), "age:menu"),
        (t("menu_10_compare", lang), "cmp:menu"),
        (t("menu_11_progress", lang), "prog:menu"),
        (t("menu_12_heroes_army", lang), "army:menu"),
        (t("menu_13_achievements", lang), "ach:menu"),
        (t("menu_14_current_war", lang), "war:current"),
        (t("menu_15_war_log", lang), "war:log"),
        (t("menu_16_capital", lang), "cap:menu"),
        (t("menu_17_search_name", lang), "search:menu"),
        (t("menu_18_store", lang), "store:menu"),
    ]
    for label, cb in items:
        b.button(text=label, callback_data=cb)
    b.adjust(2)

    b.row(
        InlineKeyboardButton(text=t("btn_dev_manager", lang), callback_data="dev:menu"),
        InlineKeyboardButton(
            text="🤖 المدير الذكي (AI)" if lang == "ar" else "🤖 AI Manager",
            callback_data="ai:menu",
        ),
    )
    b.row(
        InlineKeyboardButton(text=t("btn_lang_toggle", lang), callback_data="settings:lang"),
        InlineKeyboardButton(text=t("btn_settings", lang), callback_data="settings:menu"),
    )
    if is_admin:
        b.row(InlineKeyboardButton(text=t("btn_admin", lang), callback_data="admin:menu"))
    return b.as_markup()


def ai_menu_kb(mode: str, lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if mode != "active":
        b.button(text="▶️ تشغيل تلقائي" if lang == "ar" else "▶️ Start Auto", callback_data="ai:start")
    else:
        b.button(text="⏸️ إيقاف مؤقت" if lang == "ar" else "⏸️ Pause", callback_data="ai:pause")
    b.button(text="⏹️ إيقاف كامل" if lang == "ar" else "⏹️ Stop", callback_data="ai:stop")
    b.button(text="📋 الأولويات" if lang == "ar" else "📋 Priorities", callback_data="ai:priorities")
    b.button(text="📅 التقرير اليومي" if lang == "ar" else "📅 Daily Report", callback_data="ai:daily")
    b.button(text="📊 الحالة" if lang == "ar" else "📊 Status", callback_data="ai:status")
    b.button(text="🗣️ إرسال أمر طبيعي" if lang == "ar" else "🗣️ Send Command", callback_data="ai:instruct")
    b.adjust(2)
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def settings_kb(lang: str = "ar", *, notifications_enabled: bool = True) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    notif_text = (
        ("🔕 إيقاف الإشعارات" if lang == "ar" else "🔕 Mute Notifications")
        if notifications_enabled
        else ("🔔 تفعيل الإشعارات" if lang == "ar" else "🔔 Enable Notifications")
    )
    b.row(InlineKeyboardButton(text=t("btn_lang_toggle", lang), callback_data="settings:lang"))
    b.row(InlineKeyboardButton(text="🌍 اختيار المنطقة / Region", callback_data="settings:locations"))
    b.row(InlineKeyboardButton(text=notif_text, callback_data="settings:toggle_notif"))
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def locations_kb(lang: str = "ar", *, prefix: str = "loc:set:", back_cb: str = "settings:menu") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for loc_id, ar_name, en_name in POPULAR_LOCATIONS:
        b.button(text=ar_name if lang == "ar" else en_name, callback_data=f"{prefix}{loc_id}")
    b.adjust(2)
    b.row(*nav_row(lang, back_cb=back_cb))
    return b.as_markup()


def accounts_menu_kb(accounts: Sequence[PlayerAccount], active_tag: str | None, lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for acc in accounts:
        mark = "✅ " if acc.player_tag == active_tag else "▫️ "
        ver = " 🛡️" if acc.is_verified else ""
        label = f"{mark}{acc.alias or acc.cached_name or acc.player_tag} ({acc.player_tag}){ver}"
        b.row(InlineKeyboardButton(text=label[:58], callback_data=f"acc:view:{acc.player_tag}"))
    b.row(
        InlineKeyboardButton(
            text="➕ إضافة حساب" if lang == "ar" else "➕ Add Account",
            callback_data="acc:add",
        )
    )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def account_detail_kb(player_tag: str, is_active: bool, lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if not is_active:
        b.row(
            InlineKeyboardButton(
                text="✅ تعيين كحساب نشط" if lang == "ar" else "✅ Set as Active",
                callback_data=f"acc:switch:{player_tag}",
            )
        )
    b.row(
        InlineKeyboardButton(
            text="📊 تحليل الملف" if lang == "ar" else "📊 Analyze",
            callback_data=f"player:tag:{player_tag}",
        ),
        InlineKeyboardButton(
            text="🛡️ توثيق الملكية" if lang == "ar" else "🛡️ Verify Token",
            callback_data=f"acc:verify:{player_tag}",
        ),
    )
    b.row(
        InlineKeyboardButton(
            text="🗑️ إزالة الحساب" if lang == "ar" else "🗑️ Remove",
            callback_data=f"acc:del:{player_tag}",
        )
    )
    b.row(*nav_row(lang, back_cb="acc:menu"))
    return b.as_markup()


def player_actions_kb(player_tag: str, lang: str = "ar", *, back_cb: str = "home") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⚔️ الأبطال والجيش" if lang == "ar" else "⚔️ Heroes & Army", callback_data=f"army:tag:{player_tag}")
    b.button(text="🏅 الإنجازات" if lang == "ar" else "🏅 Achievements", callback_data=f"ach:tag:{player_tag}")
    b.button(text="🏗️ البيت الليلي" if lang == "ar" else "🏗️ Builder Base", callback_data=f"bb:tag:{player_tag}")
    b.button(text="⏳ عمر الحساب" if lang == "ar" else "⏳ Account Age", callback_data=f"age:tag:{player_tag}")
    b.button(text="📈 تتبع التقدم" if lang == "ar" else "📈 Progress", callback_data=f"prog:tag:{player_tag}")
    b.button(text="🔄 تحديث" if lang == "ar" else "🔄 Refresh", callback_data=f"player:refresh:{player_tag}")
    b.adjust(2)
    b.row(
        InlineKeyboardButton(
            text="🔍 فحص تاج آخر" if lang == "ar" else "🔍 Another Tag",
            callback_data="player:ask",
        )
    )
    b.row(*nav_row(lang, back_cb=back_cb))
    return b.as_markup()


def rankings_kb(kind: str, location_id: str, lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(
            text="🌍 تغيير المنطقة" if lang == "ar" else "🌍 Change Region",
            callback_data=f"rank:locs:{kind}",
        ),
        InlineKeyboardButton(
            text=t("btn_refresh", lang),
            callback_data=f"rank:show:{kind}:{location_id}",
        ),
    )
    b.row(
        InlineKeyboardButton(text="🏆 لاعبون" if lang == "ar" else "🏆 Players", callback_data=f"rank:show:players:{location_id}"),
        InlineKeyboardButton(text="🏰 كلانات" if lang == "ar" else "🏰 Clans", callback_data=f"rank:show:clans:{location_id}"),
    )
    b.row(
        InlineKeyboardButton(text="🌙 بيت ليلي" if lang == "ar" else "🌙 BB Players", callback_data=f"rank:show:bb_players:{location_id}"),
        InlineKeyboardButton(text="🏛️ العاصمة" if lang == "ar" else "🏛️ Capital", callback_data=f"rank:show:capitals:{location_id}"),
    )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def village_menu_kb(lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(
            text="➕ إضافة إدخال يدوي [USER]" if lang == "ar" else "➕ Add Manual Entry [USER]",
            callback_data="vil:add_manual",
        )
    )
    b.row(
        InlineKeyboardButton(
            text="👷 إضافة عامل/بناء [USER]" if lang == "ar" else "👷 Add Builder Slot [USER]",
            callback_data="vil:add_builder",
        )
    )
    b.row(
        InlineKeyboardButton(
            text="📄 تحليل ملف تصدير القرية JSON" if lang == "ar" else "📄 Inspect Village JSON Export",
            callback_data="vil:import_json",
        )
    )
    b.row(
        InlineKeyboardButton(
            text="🛠️ فتح مدير التطوير" if lang == "ar" else "🛠️ Open Dev Manager",
            callback_data="dev:menu",
        )
    )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def dev_menu_kb(goals: Sequence[DevelopmentGoal], lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="🎯 إضافة هدف" if lang == "ar" else "🎯 Add Goal", callback_data="dev:add_goal"),
        InlineKeyboardButton(text="👷 العمال [USER]" if lang == "ar" else "👷 Builders [USER]", callback_data="vil:add_builder"),
    )
    b.row(
        InlineKeyboardButton(text="📅 الخطة اليومية" if lang == "ar" else "📅 Daily Plan", callback_data="dev:plan:daily"),
        InlineKeyboardButton(text="🗓️ الخطة الأسبوعية" if lang == "ar" else "🗓️ Weekly Plan", callback_data="dev:plan:weekly"),
    )
    for g in goals[:8]:
        if g.status == "active":
            b.row(
                InlineKeyboardButton(
                    text=f"✅ {g.title[:42]}",
                    callback_data=f"dev:done:{g.id}",
                ),
                InlineKeyboardButton(text="🗑️", callback_data=f"dev:del:{g.id}"),
            )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def plan_kb(items: Sequence[DevelopmentPlan], plan_type: str, lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for it in items[:10]:
        mark = "☑️" if it.is_completed else "⬜"
        b.row(InlineKeyboardButton(text=f"{mark} {it.title[:48]}", callback_data=f"dev:ptoggle:{plan_type}:{it.id}"))
    b.row(
        InlineKeyboardButton(
            text="➕ إضافة مهمة" if lang == "ar" else "➕ Add Task",
            callback_data=f"dev:padd:{plan_type}",
        )
    )
    b.row(*nav_row(lang, back_cb="dev:menu"))
    return b.as_markup()


def monitors_menu_kb(monitors: Sequence[MonitoredTarget], lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="👤 مراقبة لاعب" if lang == "ar" else "👤 Track Player", callback_data="mon:add:player"),
        InlineKeyboardButton(text="🏰 مراقبة كلان" if lang == "ar" else "🏰 Track Clan", callback_data="mon:add:clan"),
    )
    b.row(
        InlineKeyboardButton(text="⚔️ مراقبة حرب" if lang == "ar" else "⚔️ Track War", callback_data="mon:add:war"),
        InlineKeyboardButton(text="🏆 مراقبة كؤوس" if lang == "ar" else "🏆 Track Trophies", callback_data="mon:add:trophies"),
    )
    for m in monitors[:10]:
        icon = "🟢" if m.is_active else "⏸️"
        b.row(
            InlineKeyboardButton(
                text=f"{icon} {m.target_type}:{m.target_tag} ({m.interval_minutes}m)",
                callback_data=f"mon:toggle:{m.id}",
            ),
            InlineKeyboardButton(text="🗑️", callback_data=f"mon:del:{m.id}"),
        )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def intervals_kb(lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for mins in (5, 15, 30, 60, 180):
        label = f"{mins} دقيقة" if lang == "ar" else f"{mins} min"
        b.button(text=label, callback_data=f"mon:int:{mins}")
    b.adjust(3)
    b.row(InlineKeyboardButton(text=t("btn_cancel", lang), callback_data="mon:menu"))
    return b.as_markup()


def search_menu_kb(lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(
            text="👤 بحث بالاسم في فهرس البوت" if lang == "ar" else "👤 Search Player Name (Local Index)",
            callback_data="search:player_name",
        )
    )
    b.row(
        InlineKeyboardButton(
            text="🏰 بحث باسم الكلان ← استعراض الأعضاء [API]" if lang == "ar" else "🏰 Search Clan Name → Members [API]",
            callback_data="search:clan_name",
        )
    )
    b.row(
        InlineKeyboardButton(
            text="🔎 بحث مباشر بتاج اللاعب [API]" if lang == "ar" else "🔎 Lookup by Player Tag [API]",
            callback_data="player:ask",
        )
    )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def store_kb(items: Sequence[ServiceCatalogItem], lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for it in items:
        title = it.title_ar if lang == "ar" else it.title_en
        b.row(
            InlineKeyboardButton(
                text=f"🛒 {title} — {it.price:.2f} {it.currency}",
                callback_data=f"store:buy:{it.id}",
            )
        )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()


def admin_menu_kb(lang: str = "ar") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="📊 الإحصائيات" if lang == "ar" else "📊 Statistics", callback_data="admin:stats"),
        InlineKeyboardButton(text="📡 استخدام API" if lang == "ar" else "📡 API Usage", callback_data="admin:api"),
    )
    b.row(
        InlineKeyboardButton(text="🧾 سجل الأخطاء" if lang == "ar" else "🧾 Error Logs", callback_data="admin:errors"),
        InlineKeyboardButton(text="👥 المستخدمون" if lang == "ar" else "👥 Users", callback_data="admin:users"),
    )
    b.row(
        InlineKeyboardButton(text="📢 إرسال بث" if lang == "ar" else "📢 Broadcast", callback_data="admin:broadcast"),
        InlineKeyboardButton(text="💳 الاشتراكات" if lang == "ar" else "💳 Subscriptions", callback_data="admin:subs"),
    )
    b.row(
        InlineKeyboardButton(text="🚫 حظر/إلغاء حظر" if lang == "ar" else "🚫 Ban/Unban", callback_data="admin:ban"),
        InlineKeyboardButton(text="🛍️ إدارة الخدمات" if lang == "ar" else "🛍️ Manage Services", callback_data="admin:services"),
    )
    b.row(*nav_row(lang, back_cb="home", include_home=False))
    return b.as_markup()
