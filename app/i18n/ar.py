from __future__ import annotations

MESSAGES_AR: dict[str, str] = {
    # Navigation
    "btn_back": "🔙 رجوع",
    "btn_home": "🏠 الرئيسية",
    "btn_cancel": "❌ إلغاء",
    "btn_refresh": "🔄 تحديث",
    "btn_prev": "◀️ السابق",
    "btn_next": "التالي ▶️",
    "btn_lang_toggle": "🌐 English",
    "btn_settings": "⚙️ الإعدادات",
    "btn_dev_manager": "🛠️ مدير التطوير",
    "btn_admin": "👑 لوحة الإدارة",

    # Welcome / Home
    "home_title": (
        "⚔️ <b>مرحباً بك في بوت كلاش أوف كلانس المتقدم</b>\n\n"
        "منصتك الشاملة لإدارة الحسابات، تحليل القرى، مراقبة الكلانات والحروب، وتخطيط التطوير الذكي.\n\n"
        "👤 <b>الحساب النشط:</b> {active_account}\n"
        "🌍 <b>المنطقة:</b> {location_name} | 🗣️ <b>اللغة:</b> العربية\n\n"
        "<i>ملاحظة شفافية البيانات:</i>\n"
        "• <code>[API]</code> بيانات رسمية من API سوبرسيل\n"
        "• <code>[EST]</code> تقديرات حسابية (غير مؤكدة رسمياً)\n"
        "• <code>[USER]</code> بيانات مُدخلة يدوياً منك"
    ),
    "no_active_account": "لا يوجد (أضف حساباً من «حساباتي»)",

    # 18 Main Menu Sections
    "menu_1_accounts": "1️⃣ حساباتي",
    "menu_2_leader": "2️⃣ أدوات القادة",
    "menu_3_player": "3️⃣ تحليل اللاعب",
    "menu_4_monitoring": "4️⃣ المراقبة",
    "menu_5_best_players": "5️⃣ أفضل اللاعبين",
    "menu_6_best_clans": "6️⃣ أفضل الكلانات",
    "menu_7_builder_base": "7️⃣ البيت الليلي",
    "menu_8_village": "8️⃣ فحص القرية",
    "menu_9_account_age": "9️⃣ عمر الحساب",
    "menu_10_compare": "🔟 مقارنة لاعبين",
    "menu_11_progress": "1️⃣1️⃣ تتبع التقدم",
    "menu_12_heroes_army": "1️⃣2️⃣ الأبطال والجيش",
    "menu_13_achievements": "1️⃣3️⃣ الإنجازات",
    "menu_14_current_war": "1️⃣4️⃣ الحرب الحالية",
    "menu_15_war_log": "1️⃣5️⃣ سجل الحروب",
    "menu_16_capital": "1️⃣6️⃣ عاصمة الكلان",
    "menu_17_search_name": "1️⃣7️⃣ بحث بالاسم",
    "menu_18_store": "1️⃣8️⃣ متجر الخدمات",

    # Common prompts & errors
    "prompt_player_tag": "📩 أرسل تاج اللاعب (مثال: <code>#2PP</code> أو <code>2PP</code>):",
    "prompt_clan_tag": "🏰 أرسل تاج الكلان (مثال: <code>#2PP</code> أو <code>2PP</code>):",
    "prompt_cancelled": "✅ تم إلغاء العملية.",
    "err_invalid_tag": "⚠️ التاج غير صالح. استخدم أحرف وأرقام كلاش الرسمية فقط (مثل <code>#2PP</code>).",
    "err_not_found": "🔍 لم يتم العثور على اللاعب أو الكلان المطلوب في API الرسمي.",
    "err_forbidden": (
        "🚫 تم رفض الوصول من API الرسمي (403).\n"
        "تحقق من صلاحية <code>COC_API_TOKEN</code> ومن إضافة عنوان IP الخادم في لوحة مطوري سوبرسيل، "
        "أو قد يكون سجل الحروب خاصاً بالكلان."
    ),
    "err_private_warlog": "🔒 سجل الحروب لهذا الكلان <b>خاص</b> ولا يتيحه الـ API الرسمي.",
    "err_rate_limit": "⏳ تم تجاوز حد الطلبات مؤقتاً (429). حاول مجدداً بعد لحظات.",
    "err_maintenance": "🛠️ خوادم كلاش أوف كلانس في صيانة حالياً (503). يرجى المحاولة لاحقاً.",
    "err_not_configured": (
        "⚙️ لم يتم إعداد مفتاح <code>COC_API_TOKEN</code> بعد.\n"
        "يرجى إضافة المفتاح الرسمي من <code>developer.clashofclans.com</code> في ملف <code>.env</code>."
    ),
    "err_generic": "⚠️ حدث خطأ غير متوقع أثناء تنفيذ الطلب. تم تسجيله لفريق الإدارة.",
    "err_banned": "🚫 تم إيقاف وصولك للبوت من قِبل الإدارة.",
    "err_quota": "⚠️ وصلت للحد الأقصى المسموح في باقتك الحالية ({limit}).",
    "cache_notice": "\n<i>(نسخة مخبأة مؤقتاً بسبب ضغط/انقطاع مؤقت)</i>",
    "lang_switched": "✅ تم تغيير اللغة إلى <b>العربية</b>.",
    "settings_title": (
        "⚙️ <b>إعدادات الحساب</b>\n\n"
        "• <b>اللغة:</b> {lang}\n"
        "• <b>المنطقة الافتراضية للمتصدرين:</b> {location}\n"
        "• <b>الباقة الحالية:</b> {plan}\n"
        "• <b>الإشعارات:</b> {notif_status}"
    ),
    "notif_on": "🔔 مفعلة",
    "notif_off": "🔕 متوقفة",
    "saved": "✅ تم الحفظ بنجاح.",
    "deleted": "🗑️ تم الحذف.",
    "need_account_first": "ℹ️ لا يوجد لديك حساب نشط بعد. أضف تاج حسابك من «حساباتي» أو أدخل تاجاً مباشرة.",
    "need_clan_first": "ℹ️ الحساب النشط غير منضم لكلان حالياً. يمكنك إدخال تاج كلان يدوياً.",
    "loading": "⏳ جاري جلب البيانات الرسمية...",
    "unauthorized": "⛔ هذا القسم مخصص لمديري البوت فقط.",
}
