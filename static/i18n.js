/* ═══════════════════════════════════════════════════════════
   AL SAEB CRM — i18n (Arabic / English)
   Usage:
     <element data-i18n="key">عربي default</element>
     <input data-i18n-placeholder="key" placeholder="..."/>
     <element data-i18n-title="key" title="..."/>
   Then call: applyI18n();
   Toggle: setLang('en') | setLang('ar')
   ═══════════════════════════════════════════════════════════ */

const I18N = {
  ar: {
    // ─── Navigation ───
    nav_dashboard: 'لوحة التحكم',
    nav_leads: 'الليدز',
    nav_listings: 'العقارات',
    nav_owners: 'الملاك',
    nav_transactions: 'العمليات',
    nav_offplan: 'مشاريع قيد الإنشاء',
    nav_projects: 'المشاريع',
    nav_ads: 'الإعلانات',
    nav_team: 'الفريق',
    nav_attendance: 'الحضور',
    nav_monthly_attendance: 'الحضور الشهري',
    nav_webhooks: 'وصلات الربط',
    nav_leaderboard: 'لوحة الشرف',
    nav_feed: 'النشاطات',
    nav_audit: 'سجل الأدمن',
    nav_rotation: 'التوزيع',
    nav_workflow: 'سير العمل',
    nav_kpi: 'مؤشرات الأداء',
    nav_map: 'الخريطة',
    nav_customfields: 'الحقول المخصصة',
    nav_database: 'قاعدة البيانات',
    nav_distribute: 'توزيع الليدز',
    nav_game_events: 'أحداث اللعبة',
    nav_archive: 'الأرشيف',
    lang: 'اللغة',
    // ─── Common ───
    home: 'الرئيسية',
    settings: 'إعدادات',
    logout: 'خروج',
    login: 'دخول',
    save: 'حفظ',
    cancel: 'إلغاء',
    delete: 'حذف',
    edit: 'تعديل',
    add: 'إضافة',
    search: 'بحث',
    filter: 'تصفية',
    close: 'إغلاق',
    confirm: 'تأكيد',
    yes: 'نعم',
    no: 'لا',
    loading: 'جاري التحميل...',
    no_data: 'لا توجد بيانات',
    actions: 'إجراءات',
    name: 'الاسم',
    email: 'الإيميل',
    phone: 'الموبايل',
    role: 'الدور',
    status: 'الحالة',
    created_at: 'تاريخ الإنشاء',
    updated_at: 'آخر تحديث',
    notes: 'ملاحظات',
    description: 'الوصف',
    type: 'النوع',
    price: 'السعر',
    quantity: 'الكمية',
    total: 'الإجمالي',
    date: 'التاريخ',
    time: 'الوقت',
    today: 'اليوم',
    yesterday: 'أمس',
    week: 'الأسبوع',
    month: 'الشهر',
    year: 'السنة',
    welcome: 'أهلاً',
    overview: 'نظرة عامة',
    admin_panel: 'لوحة تحكم الأدمن',
    employee_page: 'صفحة الموظف',
    password: 'كلمة السر',
    forgot_password: 'نسيت كلمة السر؟',
    // ─── Agent UI ───
    level: 'مستوى',
    xp: 'XP',
    coins: 'عملات',
    energy: 'طاقة',
    stamina: 'الطاقة',
    streak: 'متواصل',
    days_in_row: 'يوم متواصل',
    claim_bonus: 'استلم',
    daily_bonus: 'بونص يومي',
    check_in: 'وصلت',
    check_out: 'انصراف',
    attendance_log: 'تسجيل الحضور',
    arrival_logged: 'سجل وصولك للمكتب',
    quests: 'مهمات',
    your_quests_today: 'مهماتك اليوم',
    new_whatsapp: 'رسائل واتساب جديدة',
    no_new_messages: 'لا يوجد رسائل جديدة',
    your_rank: 'ترتيبك',
    badges: 'الشارات',
    notifications: 'الإشعارات',
    clear_all: 'مسح الكل',
    no_notifications: 'لا يوجد إشعارات',
    work_time: 'وقت العمل',
    deals: 'الصفقات',
    deal: 'صفقة',
    calls: 'مكالمات',
    call: 'مكالمة',
    messages: 'رسائل',
    message: 'رسالة',
    today_msgs: 'رسالة اليوم',
    today_calls: 'مكالمة اليوم',
    today_deals: 'صفقة اليوم',
    professional_mode: 'الوضع الاحترافي',
    game_mode: 'وضع اللعبة',
    // ─── Status labels ───
    status_new: 'جديد',
    status_contacted: 'تم التواصل',
    status_interested: 'مهتم',
    status_meeting_set: 'اجتماع محدد',
    status_negotiation: 'تفاوض',
    status_closed_won: 'فاز 🏆',
    status_closed_lost: 'خسارة',
    status_rejected: 'غير مهتم',
    status_no_answer: 'لم يرد',
    // ─── Leads ───
    leads: 'الليدز',
    add_lead: 'إضافة ليد',
    lead_name: 'اسم الليد',
    lead_phone: 'الموبايل',
    lead_source: 'المصدر',
    lead_assigned_to: 'المسؤول',
    lead_status: 'الحالة',
    import_excel: 'استيراد Excel',
    export_excel: 'تصدير Excel',
    // ─── Theme toggle ───
    theme_dark: 'الوضع الداكن',
    theme_light: 'الوضع الفاتح',
    lang_arabic: 'العربية',
    lang_english: 'English',
    // ─── Misc agent ───
    back_to_crm: '← CRM',
    back: 'رجوع',
    games: 'الألعاب',
    map: 'الخريطة',
    store: 'المتجر',
    // ─── Modal ───
    crm_modal: 'CRM',
    leaderboard: 'لوحة المتصدرين',
    break_room: 'غرفة الاستراحة',
    rest_recharge: 'استريح، اشحن طاقتك',
    return_to_work: 'عودة للعمل',
    // ─── Map / Tower ───
    map_tower_title: 'برج النجاح',
    map_current_xp: 'XP حالي',
    map_xp_for_next: 'XP للمستوى القادم',
    map_coin_label: 'عملة',
    map_deal_label: 'صفقة',
    map_milestone_label: 'محطة',
    map_next_milestone: 'المحطة القادمة',
    map_help_title: '🏢 برج AL SAEB — رحلتك للقمة',
    map_help_text: 'كل ما تكسب XP، بتتقدم خطوة في البرج وتفتح محطة جديدة بإسم منطقة من دبي. كل محطة بتديك لقب جديد + كافأة. اضغط على أي محطة لتعرف تفاصيلها.',
    map_legend_unlocked: 'مفتوحة',
    map_legend_current: 'الحالية',
    map_legend_locked: 'مقفولة',
    go_to_car: 'روح لمحطتي',
    map_claim_reward: '🎁 احصل على الكافأة',
    map_claimed: '✅ تم الاستلام',
    map_status_unlocked: '✅ مفتوحة',
    map_status_current: '🎯 الحالية',
    map_status_locked: '🔒 مقفولة',
    map_district: 'المنطقة',
    map_level_req: 'المستوى المطلوب',
    map_xp_req: 'XP المطلوب',
    map_streets: '🛣️ الشوارع',
    map_cafes: '☕ كافيهات ومطاعم',
    map_rewards: '🎁 الكافآت',
    map_xp_bonus: 'XP بونس',
    map_coins_reward: 'عملات',
    map_branches_title: '🎯 فروع المهارة',
    map_branches_subtitle: 'أكمل فرع وخد كافأة إضافية',
    map_branch_calls: 'سيد المكالمات',
    map_branch_whatsapp: 'ساحر الواتساب',
    map_branch_meetings: 'محترف الاجتماعات',
    map_branch_big_deals: 'صائد الصفقات الكبيرة',
    map_branch_calls_desc: 'اعمل 10 مكالمات',
    map_branch_whatsapp_desc: 'ابعت 50 رسالة',
    map_branch_meetings_desc: 'احجز 20 اجتماع',
    map_branch_big_deals_desc: 'اقفل صفقة بقيمة 1 مليون+',
    map_claim_success: '🏆 تم استلام الكافأة!',
    map_claim_failed: 'فشل استلام الكافأة',
    map_already_claimed: 'تم الاستلام مسبقاً',
    map_not_eligible: 'لسه ما وصلتش الـ XP المطلوب',
    map_not_completed: 'لسه ما اكتملش',
    // ─── Gamification V3: Skills / Seasons / Trading ───
    skills: 'المهارات',
    skill_tree: 'شجرة المهارات',
    skill_unlock: 'فتح',
    skill_unlocked: 'مفتوحة',
    skill_locked: 'مقفولة',
    skill_requires_prev: 'يتطلب مهارة سابقة',
    skill_insufficient_coins: 'عملات غير كافية',
    skill_unlocked_toast: 'فتحت مهارة جديدة!',
    branch_closer: '💼 الإغلاق',
    branch_hunter: '🎯 الصيد',
    branch_social: '🙌 الاجتماعي',
    branch_core: '✨ أساسي',
    seasons: 'المواسم',
    season_active: 'الموسم النشِط',
    season_ends: 'ينتهي في',
    no_active_season: 'لا يوجد موسم نشِط حالياً',
    season_leaderboard: 'ترتيب الموسم',
    season_my_score: 'نقاطي',
    create_season: 'إنشاء موسم',
    trades: 'المقايضات',
    trade_offers: 'عروض المقايضة',
    trade_incoming: 'الواردة',
    trade_outgoing: 'الصادرة',
    trade_accept: 'قبول',
    trade_decline: 'رفض',
    trade_cancel: 'إلغاء',
    trade_create: 'عرض مقايضة',
    trade_sent: 'تم إرسال عرض المقايضة',
    trade_done: 'تمت المقايضة',
    no_trades: 'لا توجد عروض مقايضة',
    trade_to_placeholder: 'معرّف الموظف المستهدف',
    trade_item_placeholder: 'معرّف العنصر المملوك',
    trade_coins_placeholder: 'العملات المطلوبة',
    trade_send_btn: '🔁 إرسال العرض',
    // ─── Extra Auto-Translations ───
    'الميزات': 'الميزات',
    'الحلول': 'الحلول',
    'التكاملات': 'التكاملات',
    'الإدارة': 'الإدارة',
    'المبيعات': 'المبيعات',
    'التسويق': 'التسويق',
    'الإدارة المساندة': 'الإدارة المساندة',
    'الحسابات': 'الحسابات',
    'تقنية المعلومات': 'تقنية المعلومات',
    'محادثات البوتات': 'محادثات البوتات',
    'طلبات التوظيف': 'طلبات التوظيف',
    'توزيع الليدز': 'توزيع الليدز',
    'مباشر': 'مباشر',
    'تحديث': 'تحديث',
    'توليد مهام اليوم': 'توليد مهام اليوم',
    'الموظفين أونلاين': 'الموظفين أونلاين',
    'ترند الصفقات': 'ترند الصفقات',
    'آخر 7 أيام': 'آخر 7 أيام',
    'قمع التحويل': 'قمع التحويل',
    'أداء الحملات': 'أداء الحملات',
    'توزيع الأنشطة': 'توزيع الأنشطة',
    'أداء الفريق الأسبوعي': 'أداء الفريق الأسبوعي',
    'أبطال الفريق': 'أبطال الفريق',
    'آخر الأحداث': 'آخر الأحداث',
    'أكشن سريع': 'أكشن سريع',
    'تحديث لوحة الشرف (أسبوعي)': 'تحديث لوحة الشرف (أسبوعي)',
    'تحديث لوحة الشرف (شهري)': 'تحديث لوحة الشرف (شهري)',
    'إدارة الفريق': 'إدارة الفريق',
    'توزيع الليدز على الفريق': 'توزيع الليدز على الفريق',
    'الحملة (اختياري)': 'الحملة (اختياري)',
    'عدد الليدز': 'عدد الليدز',
    'هيوزع فقط الليدز اللي مخصصاش لأي حد لسه.': 'هيوزع فقط الليدز اللي مخصصاش لأي حد لسه.',
    'ابدأ التوزيع': 'ابدأ التوزيع',
    'إدارة العملاء المحتملين عبر مراحل المسار': 'إدارة العملاء المحتملين عبر مراحل المسار',
    'تصدير Excel': 'تصدير Excel',
    'جدول': 'جدول',
    'مسح المحدد': 'مسح المحدد',
    'كل الحالات': 'كل الحالات',
    'الاسم': 'الاسم',
    'الموبايل': 'الموبايل',
    'الحملة': 'الحملة',
    'الحالة': 'الحالة',
    'التقييم': 'التقييم',
    'المسند إليه': 'المسند إليه',
    'السابق': 'السابق',
    'التالي': 'التالي',
    'الرجوع': 'الرجوع',
    'جاري التحميل...': 'جاري التحميل...',
    'اتصال': 'اتصال',
    'مشاريع قيد الإنشاء': 'مشاريع قيد الإنشاء',
    'على الخريطة': 'على الخريطة',
    'حقول مخصصة': 'حقول مخصصة',
    'التدوير التلقائي': 'التدوير التلقائي',
    'الموافقات': 'الموافقات',
    'لوحة الشرف': 'لوحة الشرف',
    'التدفق الحي': 'التدفق الحي',
    'تقرير AI': 'تقرير AI',
    'الأرشيف': 'الأرشيف',
    'وصلات الربط': 'وصلات الربط',
    'سجل الأدمن': 'سجل الأدمن',
    'محادثات البوت': 'محادثات البوت',
    'مستندات': 'مستندات',
    'مستند': 'مستند',
    'تسجيل دخول الموظف': 'تسجيل دخول الموظف',
    'لوحة تحكم الأدمن': 'لوحة تحكم الأدمن',
    // ─── Voice Chat V4 ───
    voice_mute: 'كتم الميكروفون',
    voice_unmute: 'تفعيل الميكروفون',
    voice_connected: 'الصوت متصل ✅',
    voice_connecting: 'جاري الاتصال بالصوت... ⏳',
    voice_disconnected: 'الصوت غير متصل 🔇',
    voice_permission_denied: 'تم رفض الوصول للميكروفون ❌',
    // ─── ML Scoring V4 ───
    ml_title: 'موديل تقييم العملاء (ML)',
    ml_status: 'حالة الموديل',
    ml_trained_at: 'تاريخ التدريب',
    ml_samples: 'العينات المستخدمة',
    ml_accuracy: 'الدقة (Accuracy)',
    ml_precision: 'الدقة المحددة (Precision)',
    ml_recall: 'الاستدعاء (Recall)',
    ml_f1_score: 'درجة F1',
    ml_features: 'أهمية خصائص العميل',
    ml_train_btn: 'إعادة تدريب الموديل',
    ml_training_success: 'تم تدريب الموديل بنجاح ✅',
    ml_training_failed: 'فشل التدريب: ',
    ml_status_not_trained: 'الموديل لم يدرب بعد',
    ml_status_trained: 'نشِط ويعمل ✅',
    ml_status_training: 'جاري التدريب... ⏳',
    leveled_up_title: 'ترقّيت! ⬆️',
    ok_btn: 'تمام!',
  },
  en: {
    // ─── Navigation ───
    nav_dashboard: 'Dashboard',
    nav_leads: 'Leads',
    nav_listings: 'Listings',
    nav_owners: 'Owners',
    nav_transactions: 'Transactions',
    nav_offplan: 'Off-plan',
    nav_projects: 'Projects',
    nav_ads: 'Ads',
    nav_team: 'Team',
    nav_attendance: 'Attendance',
    nav_monthly_attendance: 'Monthly Attendance',
    nav_webhooks: 'Webhooks',
    nav_leaderboard: 'Leaderboard',
    nav_feed: 'Activity Feed',
    nav_audit: 'Audit Log',
    nav_rotation: 'Lead Rotation',
    nav_workflow: 'Workflow',
    nav_kpi: 'KPI',
    nav_map: 'Map',
    nav_customfields: 'Custom Fields',
    nav_database: 'Database',
    nav_distribute: 'Distribute Leads',
    nav_game_events: 'Game Events',
    nav_archive: 'Archive',
    lang: 'Language',
    // ─── Common ───
    home: 'Home',
    settings: 'Settings',
    logout: 'Logout',
    login: 'Login',
    save: 'Save',
    cancel: 'Cancel',
    delete: 'Delete',
    edit: 'Edit',
    add: 'Add',
    search: 'Search',
    filter: 'Filter',
    close: 'Close',
    confirm: 'Confirm',
    yes: 'Yes',
    no: 'No',
    loading: 'Loading...',
    no_data: 'No data',
    actions: 'Actions',
    name: 'Name',
    email: 'Email',
    phone: 'Phone',
    role: 'Role',
    status: 'Status',
    created_at: 'Created',
    updated_at: 'Updated',
    notes: 'Notes',
    description: 'Description',
    type: 'Type',
    price: 'Price',
    quantity: 'Quantity',
    total: 'Total',
    date: 'Date',
    time: 'Time',
    today: 'Today',
    yesterday: 'Yesterday',
    week: 'Week',
    month: 'Month',
    year: 'Year',
    welcome: 'Welcome',
    overview: 'Overview',
    admin_panel: 'Admin Panel',
    employee_page: 'Employee Page',
    password: 'Password',
    forgot_password: 'Forgot password?',
    // ─── Agent UI ───
    level: 'Level',
    xp: 'XP',
    coins: 'Coins',
    energy: 'Energy',
    stamina: 'Stamina',
    streak: 'streak',
    days_in_row: 'day streak',
    claim_bonus: 'Claim',
    daily_bonus: 'Daily bonus',
    check_in: 'Check in',
    check_out: 'Check out',
    attendance_log: 'Attendance',
    arrival_logged: 'Log your office arrival',
    quests: 'Quests',
    your_quests_today: 'Your quests today',
    new_whatsapp: 'New WhatsApp messages',
    no_new_messages: 'No new messages',
    your_rank: 'Your Rank',
    badges: 'Badges',
    notifications: 'Notifications',
    clear_all: 'Clear all',
    no_notifications: 'No notifications',
    work_time: 'Work time',
    deals: 'Deals',
    deal: 'Deal',
    calls: 'Calls',
    call: 'Call',
    messages: 'Messages',
    message: 'Message',
    today_msgs: 'Today messages',
    today_calls: 'Today calls',
    today_deals: 'Today deals',
    professional_mode: 'Professional Mode',
    game_mode: 'Game Mode',
    // ─── Status labels ───
    status_new: 'New',
    status_contacted: 'Contacted',
    status_interested: 'Interested',
    status_meeting_set: 'Meeting Set',
    status_negotiation: 'Negotiation',
    status_closed_won: 'Closed Won 🏆',
    status_closed_lost: 'Closed Lost',
    status_rejected: 'Not Interested',
    status_no_answer: 'No Answer',
    // ─── Leads ───
    leads: 'Leads',
    add_lead: 'Add Lead',
    lead_name: 'Lead Name',
    lead_phone: 'Phone',
    lead_source: 'Source',
    lead_assigned_to: 'Assigned to',
    lead_status: 'Status',
    import_excel: 'Import Excel',
    export_excel: 'Export Excel',
    // ─── Theme toggle ───
    theme_dark: 'Dark Mode',
    theme_light: 'Light Mode',
    lang_arabic: 'العربية',
    lang_english: 'English',
    // ─── Misc agent ───
    back_to_crm: 'CRM →',
    back: 'Back',
    games: 'Games',
    map: 'Map',
    store: 'Store',
    // ─── Modal ───
    crm_modal: 'CRM',
    leaderboard: 'Leaderboard',
    break_room: 'Break Room',
    rest_recharge: 'Rest, recharge your energy',
    return_to_work: 'Return to work',
    // ─── Map / Tower ───
    map_tower_title: 'Tower of Success',
    map_current_xp: 'XP',
    map_xp_for_next: 'XP for next level',
    map_coin_label: 'coins',
    map_deal_label: 'deals',
    map_milestone_label: 'station',
    map_next_milestone: 'NEXT MILESTONE',
    map_help_title: '🏢 AL SAEB Tower — Your Journey to the Top',
    map_help_text: 'As you earn XP, you climb the tower and unlock new stations named after Dubai districts. Each station grants a new title plus rewards. Tap any station to see details.',
    map_legend_unlocked: 'unlocked',
    map_legend_current: 'current',
    map_legend_locked: 'locked',
    go_to_car: 'Go to my station',
    map_claim_reward: '🎁 Claim Reward',
    map_claimed: '✅ Claimed',
    map_status_unlocked: '✅ Unlocked',
    map_status_current: '🎯 Current',
    map_status_locked: '🔒 Locked',
    map_district: 'District',
    map_level_req: 'Level Required',
    map_xp_req: 'XP Required',
    map_streets: '🛣️ Streets',
    map_cafes: '☕ Cafes & Restaurants',
    map_rewards: '🎁 Rewards',
    map_xp_bonus: 'XP Bonus',
    map_coins_reward: 'coins',
    map_branches_title: '🎯 Skill Branches',
    map_branches_subtitle: 'Master a branch for a bonus reward',
    map_branch_calls: 'Master Caller',
    map_branch_whatsapp: 'WhatsApp Wizard',
    map_branch_meetings: 'Meeting Pro',
    map_branch_big_deals: 'Big Deal Closer',
    map_branch_calls_desc: 'Make 10 calls',
    map_branch_whatsapp_desc: 'Send 50 messages',
    map_branch_meetings_desc: 'Book 20 meetings',
    map_branch_big_deals_desc: 'Close a 1M+ deal',
    map_claim_success: '🏆 Reward claimed!',
    map_claim_failed: 'Failed to claim reward',
    map_already_claimed: 'Already claimed',
    map_not_eligible: 'Not enough XP yet',
    map_not_completed: 'Not yet completed',
    // ─── Gamification V3: Skills / Seasons / Trading ───
    skills: 'Skills',
    skill_tree: 'Skill Tree',
    skill_unlock: 'Unlock',
    skill_unlocked: 'Unlocked',
    skill_locked: 'Locked',
    skill_requires_prev: 'Requires previous skill',
    skill_insufficient_coins: 'Not enough coins',
    skill_unlocked_toast: 'New skill unlocked!',
    branch_closer: '💼 Closer',
    branch_hunter: '🎯 Hunter',
    branch_social: '🙌 Social',
    branch_core: '✨ Core',
    seasons: 'Seasons',
    season_active: 'Active Season',
    season_ends: 'Ends',
    no_active_season: 'No active season right now',
    season_leaderboard: 'Season Leaderboard',
    season_my_score: 'My Score',
    create_season: 'Create Season',
    trades: 'Trades',
    trade_offers: 'Trade Offers',
    trade_incoming: 'Incoming',
    trade_outgoing: 'Outgoing',
    trade_accept: 'Accept',
    trade_decline: 'Decline',
    trade_cancel: 'Cancel',
    trade_create: 'Offer Trade',
    trade_sent: 'Trade offer sent',
    trade_done: 'Trade completed',
    no_trades: 'No trade offers',
    trade_to_placeholder: 'Target Employee ID',
    trade_item_placeholder: 'Owned Item ID',
    trade_coins_placeholder: 'Requested Coins',
    trade_send_btn: '🔁 Send Offer',
    // ─── Extra Auto-Translations ───
    'الميزات': 'Features',
    'الحلول': 'Solutions',
    'التكاملات': 'Integrations',
    'الإدارة': 'Management',
    'المبيعات': 'Sales',
    'التسويق': 'Marketing',
    'الإدارة المساندة': 'Back Office',
    'الحسابات': 'Accounts',
    'تقنية المعلومات': 'IT',
    'محادثات البوتات': 'Bot Chats',
    'طلبات التوظيف': 'Job Applications',
    'توزيع الليدز': 'Distribute Leads',
    'مباشر': 'Live',
    'تحديث': 'Refresh',
    'توليد مهام اليوم': 'Generate Daily Quests',
    'الموظفين أونلاين': 'Online Employees',
    'ترند الصفقات': 'Deals Trend',
    'آخر 7 أيام': 'Last 7 Days',
    'قمع التحويل': 'Conversion Funnel',
    'أداء الحملات': 'Campaigns Performance',
    'توزيع الأنشطة': 'Activity Distribution',
    'أداء الفريق الأسبوعي': 'Weekly Team Performance',
    'أبطال الفريق': 'Team Heroes',
    'آخر الأحداث': 'Recent Events',
    'أكشن سريع': 'Quick Actions',
    'تحديث لوحة الشرف (أسبوعي)': 'Refresh Leaderboard (Weekly)',
    'تحديث لوحة الشرف (شهري)': 'Refresh Leaderboard (Monthly)',
    'إدارة الفريق': 'Team Management',
    'توزيع الليدز على الفريق': 'Distribute Leads to Team',
    'الحملة (اختياري)': 'Campaign (Optional)',
    'عدد الليدز': 'Leads Count',
    'هيوزع فقط الليدز اللي مخصصاش لأي حد لسه.': 'Will only distribute unassigned leads.',
    'ابدأ التوزيع': 'Start Distribution',
    'إدارة العملاء المحتملين عبر مراحل المسار': 'Manage leads across pipeline stages',
    'تصدير Excel': 'Export Excel',
    'جدول': 'Table',
    'مسح المحدد': 'Delete Selected',
    'كل الحالات': 'All Statuses',
    'الاسم': 'Name',
    'الموبايل': 'Mobile',
    'الحملة': 'Campaign',
    'الحالة': 'Status',
    'التقييم': 'Evaluation',
    'المسند إليه': 'Assigned to',
    'السابق': 'Previous',
    'التالي': 'Next',
    'الرجوع': 'Back',
    'جاري التحميل...': 'Loading...',
    'اتصال': 'Call',
    'مشاريع قيد الإنشاء': 'Off-Plan Projects',
    'على الخريطة': 'On Map',
    'حقول مخصصة': 'Custom Fields',
    'التدوير التلقائي': 'Auto Rotation',
    'الموافقات': 'Approvals',
    'لوحة الشرف': 'Leaderboard',
    'التدفق الحي': 'Live Stream',
    'تقرير AI': 'AI Report',
    'الأرشيف': 'Archive',
    'وصلات الربط': 'Webhooks',
    'سجل الأدمن': 'Admin Log',
    'محادثات البوت': 'Bot Chats',
    'مستندات': 'Documents',
    'مستند': 'Document',
    'تسجيل دخول الموظف': 'Employee Login',
    'لوحة تحكم الأدمن': 'Admin Dashboard',
    // ─── Voice Chat V4 ───
    voice_mute: 'Mute Microphone',
    voice_unmute: 'Unmute Microphone',
    voice_connected: 'Voice Connected ✅',
    voice_connecting: 'Connecting Voice... ⏳',
    voice_disconnected: 'Voice Disconnected 🔇',
    voice_permission_denied: 'Microphone permission denied ❌',
    // ─── ML Scoring V4 ───
    ml_title: 'Lead Scoring Model (ML)',
    ml_status: 'Model Status',
    ml_trained_at: 'Trained At',
    ml_samples: 'Samples Used',
    ml_accuracy: 'Accuracy',
    ml_precision: 'Precision',
    ml_recall: 'Recall',
    ml_f1_score: 'F1-Score',
    ml_features: 'Feature Importances',
    ml_train_btn: 'Retrain Model',
    ml_training_success: 'Model trained successfully ✅',
    ml_training_failed: 'Training failed: ',
    ml_status_not_trained: 'Not trained yet',
    ml_status_trained: 'Active ✅',
    ml_status_training: 'Training... ⏳',
    leveled_up_title: 'Leveled Up! ⬆️',
    ok_btn: 'OK!',
  },
};

// Get current language (defaults to Arabic)
function getLang() {
  return localStorage.getItem('alsaeb_lang') || 'ar';
}

// Translate a single key
function t(key, lang) {
  lang = lang || getLang();
  return (I18N[lang] && I18N[lang][key]) || (I18N.ar[key]) || key;
}

// Translate a raw DB status value (e.g. 'closed_won' → 'status_closed_won' key).
// Falls back to the raw value (humanized) if no translation exists.
function tStatus(status, lang) {
  if (!status) return '';
  const key = 'status_' + String(status).toLowerCase().trim();
  const dict = I18N[lang || getLang()] || I18N.ar;
  if (dict[key]) return dict[key];
  if (I18N.ar[key]) return I18N.ar[key];
  return String(status).replace(/_/g, ' ');
}

// Apply translations to all elements with data-i18n* attributes
let _i18nApplying = false;
function applyI18n(lang) {
  lang = lang || getLang();
  const dict = I18N[lang] || I18N.ar;
  const isEn = lang === 'en';
  _i18nApplying = true;          // pause the MutationObserver while we edit the DOM

  // Text content standard
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.getAttribute('data-i18n');
    if (dict[key]) el.textContent = dict[key];
  });
  // Placeholder standard
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    const key = el.getAttribute('data-i18n-placeholder');
    if (dict[key]) el.setAttribute('placeholder', dict[key]);
  });
  // Title attribute standard
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    const key = el.getAttribute('data-i18n-title');
    if (dict[key]) el.setAttribute('title', dict[key]);
  });
  // Aria-label standard
  document.querySelectorAll('[data-i18n-aria]').forEach(el => {
    const key = el.getAttribute('data-i18n-aria');
    if (dict[key]) el.setAttribute('aria-label', dict[key]);
  });

  // Dynamic Traversal to translate raw hardcoded strings in HTML (without data-i18n)
  try {
    const walker = document.createTreeWalker(
      document.body || document.documentElement,
      NodeFilter.SHOW_TEXT,
      {
        acceptNode: function(node) {
          const parent = node.parentElement;
          if (!parent) return NodeFilter.FILTER_REJECT;
          const tag = parent.tagName.toLowerCase();
          if (tag === 'script' || tag === 'style' || tag === 'textarea' || tag === 'pre' || tag === 'code') {
            return NodeFilter.FILTER_REJECT;
          }
          if (parent.hasAttribute('data-i18n') || parent.closest('[data-i18n]')) {
            return NodeFilter.FILTER_REJECT;
          }
          return NodeFilter.FILTER_ACCEPT;
        }
      },
      false
    );

    const textNodes = [];
    let node;
    while (node = walker.nextNode()) {
      textNodes.push(node);
    }

    // Build lookup maps
    const arToEn = {};
    const enToAr = {};
    for (const key in I18N.ar) {
      const arVal = I18N.ar[key];
      const enVal = I18N.en[key];
      if (arVal && enVal) {
        arToEn[arVal.trim()] = enVal.trim();
        enToAr[enVal.trim()] = arVal.trim();
      }
    }
    // Merge the bulk extra dictionary (static/i18n_extra.js) so every
    // hardcoded UI string switches too — not just the data-i18n keys.
    if (window.I18N_EXTRA) {
      for (const arVal in window.I18N_EXTRA) {
        const enVal = window.I18N_EXTRA[arVal];
        if (arVal && enVal) {
          arToEn[arVal.trim()] = String(enVal).trim();
          enToAr[String(enVal).trim()] = arVal.trim();
        }
      }
    }

    for (const textNode of textNodes) {
      const originalText = textNode.nodeValue;
      const trimmed = originalText.trim();
      if (!trimmed) continue;

      if (isEn) {
        if (arToEn[trimmed]) {
          if (textNode.parentElement && !textNode.parentElement.hasAttribute('data-original-text')) {
            textNode.parentElement.setAttribute('data-original-text', originalText);
          }
          textNode.nodeValue = originalText.replace(trimmed, arToEn[trimmed]);
        }
      } else {
        if (textNode.parentElement && textNode.parentElement.hasAttribute('data-original-text')) {
          textNode.nodeValue = textNode.parentElement.getAttribute('data-original-text');
        } else if (enToAr[trimmed]) {
          textNode.nodeValue = originalText.replace(trimmed, enToAr[trimmed]);
        }
      }
    }

    // Auto-translate placeholders
    document.querySelectorAll('input[placeholder], textarea[placeholder]').forEach(el => {
      if (el.hasAttribute('data-i18n-placeholder')) return;
      const originalPl = el.getAttribute('placeholder');
      const trimmed = originalPl.trim();
      if (isEn) {
        if (arToEn[trimmed]) {
          if (!el.hasAttribute('data-original-placeholder')) {
            el.setAttribute('data-original-placeholder', originalPl);
          }
          el.setAttribute('placeholder', arToEn[trimmed]);
        }
      } else {
        if (el.hasAttribute('data-original-placeholder')) {
          el.setAttribute('placeholder', el.getAttribute('data-original-placeholder'));
        } else if (enToAr[trimmed]) {
          el.setAttribute('placeholder', enToAr[trimmed]);
        }
      }
    });

    // Auto-translate titles
    document.querySelectorAll('[title]').forEach(el => {
      if (el.hasAttribute('data-i18n-title')) return;
      const originalTitle = el.getAttribute('title');
      const trimmed = originalTitle.trim();
      if (isEn) {
        if (arToEn[trimmed]) {
          if (!el.hasAttribute('data-original-title')) {
            el.setAttribute('data-original-title', originalTitle);
          }
          el.setAttribute('title', arToEn[trimmed]);
        }
      } else {
        if (el.hasAttribute('data-original-title')) {
          el.setAttribute('title', el.getAttribute('data-original-title'));
        } else if (enToAr[trimmed]) {
          el.setAttribute('title', enToAr[trimmed]);
        }
      }
    });
  } catch (err) {
    console.warn('i18n DOM translation failed', err);
  }

  // Direction
  document.documentElement.setAttribute('lang', lang);
  document.documentElement.setAttribute('dir', lang === 'en' ? 'ltr' : 'rtl');

  // Release the observer on the next tick (after these mutations flush)
  setTimeout(() => { _i18nApplying = false; }, 0);
}

// Re-translate dynamically rendered content (tables, modals, toasts, etc.)
// so switching to English fully translates pages built by JS after load.
let _i18nObserver = null;
let _i18nDebounce = null;
function startI18nObserver() {
  if (_i18nObserver || !('MutationObserver' in window)) return;
  _i18nObserver = new MutationObserver(muts => {
    if (_i18nApplying) return;            // ignore our own edits
    // WARN: the page is authored in Arabic — a node added while the UI is
    // Arabic has nothing to translate, yet applyI18n used to run in full:
    // 4x querySelectorAll + a TreeWalker over every text node + rebuilding
    // two lookup maps from I18N_EXTRA (124KB) — on every render.
    // Measured: ~680ms per leads re-render, all of it wasted.
    // Switching language calls applyI18n directly, not through here.
    if (getLang() !== 'en') return;
    // Only react when real content (not just our text swaps) was added
    let relevant = false;
    for (const m of muts) {
      if (m.type === 'childList' && m.addedNodes.length) { relevant = true; break; }
    }
    if (!relevant) return;
    clearTimeout(_i18nDebounce);
    _i18nDebounce = setTimeout(() => applyI18n(), 120);
  });
  _i18nObserver.observe(document.body, { childList: true, subtree: true });
}

function setLang(lang) {
  if (lang !== 'ar' && lang !== 'en') return;
  localStorage.setItem('alsaeb_lang', lang);
  applyI18n(lang);
  // Update lang toggle button text
  const btn = document.getElementById('lang-toggle-label');
  if (btn) btn.textContent = lang === 'ar' ? 'EN' : 'ع';
  // Fire event so the app can re-render dynamic content
  window.dispatchEvent(new CustomEvent('langchange', { detail: { lang } }));
}

function toggleLang() {
  // ⚠️ **الملف ده بيتحمّل بعد `static/js/i18n.js`** (ده defer وهو
  // سكربت عادي في آخر الـbody)، فالتعريف ده بيغطّي
  // `window.toggleLang` بتاع المحرّك الجديد.
  //
  // والمحرّك الجديد هو اللي بيترجم الصفحة كلها — القديم بيترجم
  // `data-i18n` بس (القايمة الجانبية والهيدر). من غير التفويض ده
  // الزرار كان بيترجم النص ويسيب النص: القايمة إنجليزي، وتبويبات
  // التقارير وشات الوكيل عربي، لحد ما المستخدم يعمل refresh.
  if (typeof window.__toggleLangFull === 'function') {
    window.__toggleLangFull();
    return;
  }
  setLang(getLang() === 'ar' ? 'en' : 'ar');
}

// Apply immediately on script load to avoid flash
(function() {
  const lang = getLang();
  document.documentElement.setAttribute('lang', lang);
  document.documentElement.setAttribute('dir', lang === 'en' ? 'ltr' : 'rtl');
})();

document.addEventListener('DOMContentLoaded', () => {
  applyI18n();
  startI18nObserver();
  const btn = document.getElementById('lang-toggle-label');
  if (btn) btn.textContent = getLang() === 'ar' ? 'EN' : 'ع';
});

// Build a merged Arabic→English lookup (I18N + I18N_EXTRA), cached.
let _arToEnCache = null;
function _buildArToEn() {
  if (_arToEnCache) return _arToEnCache;
  const m = {};
  for (const key in I18N.ar) {
    if (I18N.ar[key] && I18N.en[key]) m[I18N.ar[key].trim()] = I18N.en[key].trim();
  }
  if (window.I18N_EXTRA) {
    for (const ar in window.I18N_EXTRA) {
      if (ar && window.I18N_EXTRA[ar]) m[ar.trim()] = String(window.I18N_EXTRA[ar]).trim();
    }
  }
  _arToEnCache = m;
  return m;
}

// ⚠️ `I18N_EXTRA` (١٢١ ك) بقى بيتحمّل **بس لو اللغة إنجليزي**، وبعد
// ما المحرّك ده يكون اشتغل (شوف `static/js/i18n-dicts-loader.js`).
//
// لو الخريطة اتبنت قبل ما القاموس يوصل، بتتكاشش **ناقصة** — والترجمة
// بتفضل شغّالة على الجزء الصغير بس، من غير أي خطأ يبان. الدالة دي
// بتبطّل الكاش عشان يتبني تاني بالقاموس الكامل.
window.__i18nExtraArrived = function () {
  _arToEnCache = null;
};

// gameT — for canvas/3D labels (Three.js sprites) that can't be translated
// by the DOM walker. Call it where a label string is created; it returns the
// English version when the active language is English, else the original.
function gameT(s) {
  if (!s || getLang() !== 'en') return s;
  const map = _buildArToEn();
  return map[String(s).trim()] || s;
}

// Expose globals
window.gameT = gameT;
window.t = t;
window.tStatus = tStatus;
window.applyI18n = applyI18n;
window.setLang = setLang;
window.toggleLang = toggleLang;
window.getLang = getLang;

/* ═══════════════════════════════════════════════════════════
   لغة التواريخ والأرقام
   ═══════════════════════════════════════════════════════════
   ⚠️ كان فيه **٤١ موضع** مكتوب فيهم `toLocaleString('ar-EG')`
   بالنص. يعني حتى وإنت شغّال إنجليزي، التواريخ بتفضل عربية
   بأرقام هندية:

       ١٢‏/٨‏/٢٠٢٦ ١٠:٤١:٤٨ ص

   ودي كانت **أكبر كتلة** في النصوص اللي مش بتتترجم — لأن
   محرك الترجمة بيشتغل على قاموس نصوص، والتاريخ نص متولّد
   وقت التشغيل فمستحيل يبقى في قاموس.

   الحل مش ترجمة — الحل إن التاريخ يتولّد باللغة الصح من الأول.

   `window.LOC` بترجّع الـlocale الحالي، والدوال تحتها بدائل
   مباشرة لـ`toLocale*String` بتتبع اللغة لوحدها.

   ⚠️ ماتكتبش `'ar-EG'` في كود جديد — استخدم الدوال دي. فيه
   اختبار بيمنع رجوع النمط. */
// ⚠️ `ar-EG` من غير `-u-nu-latn` بترجّع أرقام هندية (١٢٣) افتراضيًا.
// باقي النظام كله بيعرض أرقام لاتينية (565، 10,678) — فالتواريخ
// والأوقات كانت الاستثناء الوحيد، وده كان بيبان في سجل الأدمن
// وتقرير الموظفين كنظامين أرقام مختلفين في نفس الشاشة.
function LOC(){ return getLang() === 'en' ? 'en-GB' : 'ar-EG-u-nu-latn'; }
window.LOC = LOC;

/* بدائل بتتبع اللغة. كلها بتتحمّل قيمة فاضية/غلط وترجّع '' —
   تاريخ ناقص مايصحّش يوقّع رسم صف في جدول. */
/* ═══════════════════════════════════════════════════════════
   ⚠️ كل التواريخ بتتعرض **بتوقيت دبي**
   ═══════════════════════════════════════════════════════════
   حاجتين كانوا غلط:

   ١) الوقت كان بيتعرض بتوقيت **جهاز المستخدم**. الشركة في دبي
      والفريق ممكن يكون في مصر أو السعودية أو مسافر — يعني نفس
      صف الحضور يبان بساعة مختلفة لكل واحد، والمدير يقارن أرقام
      مش على نفس المسطرة.

   ٢) والأخطر: الباك إند بيكتب `datetime.utcnow().isoformat()` —
      نص من غير أي علامة منطقة زمنية (`2026-08-24T06:24:43`).
      و`new Date()` بتقرا النص ده على إنه **توقيت محلي** مش UTC.
      يعني الساعة بتتزحلق بفرق المنطقة كله، والرقم يبان معقول
      فمحدش يشك.

   `_dxb()` بتقرا العاري كـUTC، والدوال كلها بتعرض بتوقيت دبي. */
const APP_TZ = 'Asia/Dubai';

function _dxb(v) {
  if (v instanceof Date) return v;
  const s = String(v);
  // نص ISO من غير Z ومن غير +00:00 → نعتبره UTC (ده اللي السيرفر بيكتبه)
  if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s) && !/[Zz]|[+-]\d{2}:?\d{2}$/.test(s)) {
    return new Date(s.replace(' ', 'T') + 'Z');
  }
  return new Date(s);
}
window.toDubai = _dxb;

window.fmtDateTime = function (v, opts) {
  if (!v) return '';
  try {
    return _dxb(v).toLocaleString(LOC(), Object.assign({ timeZone: APP_TZ }, opts));
  } catch (e) { return ''; }
};
window.fmtDate = function (v, opts) {
  if (!v) return '';
  try {
    return _dxb(v).toLocaleDateString(LOC(), Object.assign({ timeZone: APP_TZ }, opts));
  } catch (e) { return ''; }
};
window.fmtTime = function (v, opts) {
  if (!v) return '';
  try {
    return _dxb(v).toLocaleTimeString(LOC(), Object.assign(
      { timeZone: APP_TZ, hour: '2-digit', minute: '2-digit' }, opts));
  } catch (e) { return ''; }
};
window.fmtNum = function (v) {
  if (v == null || v === '') return '';
  try { return Number(v).toLocaleString(LOC()); } catch (e) { return String(v); }
};
