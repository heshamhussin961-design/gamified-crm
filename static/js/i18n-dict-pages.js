/* ══════════════════════════════════════════════════════════════
 *  i18n-dict-pages.js — ترجمة الصفحات اللي برّه لوحة الأدمن (AR→EN)
 * ══════════════════════════════════════════════════════════════
 *  لحد سبتمبر 2026 كان القاموس بيغطّي `templates/admin.html` بس،
 *  لأن `tools/i18n_extract.js` كان بيقرا ١٩ ملف من `static/js/app/`
 *  وبس. الملف ده نتيجة توسيع الأداة لكل ملفات الواجهة (٥٥ ملف):
 *  صفحة الهبوط، سياسة الخصوصية، العرض العقاري، الخريطة، شجرة
 *  المهارات، وعالم الـ3D.
 *
 *  ⚠️ نفس قواعد باقي القواميس: مفيش أسماء عملاء ولا بيانات يكتبها
 *  المستخدم، ومفيش نص جوّاه رقم متغيّر (ده شغل الـRULES في
 *  `static/js/i18n.js`).
 * ══════════════════════════════════════════════════════════════ */
(function () {
  window.I18N_AR_EN = window.I18N_AR_EN || {};
  Object.assign(window.I18N_AR_EN, {

    /* ─────────── عام: أزرار وحالات ─────────── */
    '(اختياري)': '(optional)',
    'ارسل': 'Send',
    'إغلاق ✕': 'Close ✕',
    '✕ إغلاق': '✕ Close',
    '✓ مفتوح': '✓ Unlocked',
    'مفتوح': 'Unlocked',
    'مفتوحة ✓': 'Unlocked ✓',
    'مقفول': 'Locked',
    'لا': 'No',
    'خطأ': 'Error',
    'تصغير': 'Minimize',
    'قص': 'Crop',
    'كاميرا': 'Camera',
    'دخول': 'Log in',
    'اللغة': 'Language',
    'Language / اللغة': 'Language',
    'مفيش نتائج': 'No results',
    'فشل الفتح': 'Unlock failed',
    'فشل تحميل': 'Failed to load',
    'تعذّر تحميل بياناتك': 'Could not load your data',
    'بيانات غلط:': 'Invalid data:',
    'جاري الشحن...': 'Charging…',
    'جاري تحميل العرض…': 'Loading the offer…',
    'اكتب رسالتك...': 'Type your message…',
    'يكلمك...': 'is typing…',
    'مرحباً، أنا': 'Hi, I am',
    'كلمة سر جديدة': 'New password',
    'تم التوزيع بنجاح': 'Distributed successfully',
    'ليد اتوزّع': 'lead distributed',
    '⬇ تحميل PDF': '⬇ Download PDF',
    '✅ تم الاستلام': '✅ Received',
    '⟵ رجوع لتطبيق المندوب': '⟵ Back to the agent app',
    '📍 افتح في الخريطة': '📍 Open in Maps',
    '🏠 لا توجد صور': '🏠 No photos',
    '📸 صور': '📸 Photos',
    '📅 التاريخ': '📅 Date',
    '🔖 النوع': '🔖 Type',
    '💰 من': '💰 From',
    '💳 خطة السداد': '💳 Payment plan',
    '💼 الإغلاق': '💼 Closing',
    '📎 مستندات العملية (جواز / هوية / عقد)': '📎 Deal documents (passport / ID / contract)',
    '👤 المشتري/المستأجر': '👤 Buyer / tenant',
    '👤 مستشارك العقاري': '👤 Your property consultant',
    'الدفعة': 'Instalment',
    'النسبة': 'Percentage',
    'الموعد': 'Due date',
    'الموظف والعمولة': 'Agent & commission',
    'الصفقات': 'Deals',
    'من شركة': 'from',
    'ينتهي:': 'Ends:',

    /* ─────────── الخريطة والعالم الـ3D ─────────── */
    '🗺️ الخريطة': '🗺️ Map',
    '🗺️ خريطة العالم': '🗺️ World map',
    '🏠 الرئيسية': '🏠 Home',
    '🏠 البيت': '🏠 Home',
    'البيت': 'Home',
    'المكتب': 'Office',
    'حي': 'District',
    'حيّك': 'Your district',
    '🚗 روح للحي ده': '🚗 Drive to this district',
    'روح لمحطتي': 'Go to my stop',
    'دوس على أي حي': 'Tap any district',
    'فتح الخريطة بسرعة': 'Open the map quickly',
    'المسافة: -- م': 'Distance: -- m',
    'سرعة الحركة:': 'Movement speed:',
    'كم/س': 'km/h',
    'م/ث': 'm/s',
    'مستقيم': 'Straight',
    'عادي': 'Normal',
    'طاقة': 'Stamina',
    'زملاء': 'Colleagues',
    'الكوينز': 'Coins',
    'اللاعب': 'Player',
    'اللقب': 'Title',
    'مهارات': 'Skills',
    'نقاطك: ⚡': 'Your points: ⚡',
    'جاري تحميل العالم المفتوح...': 'Loading the open world…',
    'استكشف مدينة المبيعات الجديدة! 🌆': 'Explore the new sales city! 🌆',
    'عالم AL SAEB — مدينة المبيعات': 'AL SAEB World — the sales city',
    'AL SAEB — مدينة النجاح': 'AL SAEB — the city of success',
    'مدينة النجاح': 'City of success',
    '🎮 ابدأ اللعب': '🎮 Start playing',
    '🎮 العالم 3D': '🎮 3D world',
    '🎨 خصّص شخصيتك': '🎨 Customise your character',
    'لون التوهج حوالين الشخصية:': 'Glow colour around the character:',
    '⚫ أبيض/أسود': '⚫ Black & white',
    '🔧 جراج العربيات': '🔧 Car garage',
    '🏀 كرة السلة': '🏀 Basketball',
    '☕ غرفة الاستراحة': '☕ Break room',
    'استريح، اشحن طاقتك': 'Rest and recharge',
    'كل ثانية هنا تشحن لك طاقة': 'Every second here recharges your stamina',
    'عودة للعمل 💪': 'Back to work 💪',
    'ملخص إنجازاتك اليوم': "Today's achievements",
    'نهاية اليوم': 'End of day',
    'اليوم بدأ': 'The day has started',
    'بينام': 'sleeping',
    'حدث خاص!': 'Special event!',
    'شارة جديدة': 'New badge',
    'المكافأة!': 'Reward!',
    '🏆 تم!': '🏆 Done!',
    '🏆 لوحة المتصدرين': '🏆 Leaderboard',
    '📸 وضع التصوير — حرك الماوس لتحريك الكاميرا': '📸 Photo mode — move the mouse to move the camera',
    'تفعيل الصوت (WebRTC)': 'Enable voice (WebRTC)',
    'اقلب الموبايل بالعرض': 'Rotate your phone to landscape',
    'اللعبة بتشتغل أحلى في الوضع الأفقي — اقلب الجهاز أو دوس الزرار وهي هتقلب لوحدها':
      'The game plays better in landscape — rotate your device or tap the button and it will rotate for you',
    'عشان عربيتك تروح له. اسحب للتحريك، عجلة الماوس للتكبير. كل حي مبنى رئيسي يفتحلك تفاصيله ومكافأته.':
      'so your car drives there. Drag to pan, scroll to zoom. Each district has a landmark that opens its details and reward.',
    'دليل الألوان': 'Colour key',
    'تحدث ·': 'Talk ·',
    'تخصيص ·': 'Customise ·',
    'تصوير ·': 'Photo ·',
    'جري ·': 'Run ·',
    'حركة ·': 'Move ·',
    'خريطة ·': 'Map ·',
    'تفاعل/نزول ·': 'Interact / exit ·',
    'للتفاعل': 'to interact',
    'تفاعل': 'Interact',
    'فتح · 🪙': 'Unlock · 🪙',
    '· فتحت': '· unlocked',

    /* ─────────── أحياء دبي ─────────── */
    'ديرة': 'Deira',
    'بر دبي': 'Bur Dubai',
    'القوز': 'Al Quoz',
    'الخليج التجاري': 'Business Bay',
    'وسط مدينة دبي': 'Downtown Dubai',
    'دبي مارينا': 'Dubai Marina',
    'شاطئ جميرا': 'Jumeirah Beach',
    'نخلة جميرا': 'Palm Jumeirah',
    'برج خليفة': 'Burj Khalifa',
    'الكرامة': 'Al Karama',
    '☕ كافيهات ومطاعم:': '☕ Cafés & restaurants:',
    '🛣️ الشوارع:': '🛣️ Streets:',
    'بداية الرحلة من قلب دبي القديمة': 'The journey starts in the heart of old Dubai',
    'تعلم أساسيات المبيعات في السوق التراثي': 'Learn the sales basics in the heritage souk',
    'بدأت تصطاد ليدز بشكل احترافي': 'You have started hunting leads like a pro',
    'دخلت قلب الأعمال في دبي': "You have reached Dubai's business core",
    'تبيع في أرقى المناطق': 'You sell in the most prestigious areas',
    'تتعامل مع عملاء فاخرين على البحر': 'You deal with luxury clients on the waterfront',
    'الجزيرة الأشهر في العالم تحت قدميك': "The world's most famous island at your feet",
    'فاخر على فاخر — عملاؤك من النخبة': 'Luxury upon luxury — your clients are the elite',
    'القمة! أعلى منصب في AL SAEB': 'The summit! The highest rank in AL SAEB',
    'تواصل مع أول عملائك': 'Reach out to your first clients',

    /* ─────────── شجرة المهارات والمواسم ─────────── */
    '🌳 شجرة المهارات': '🌳 Skills tree',
    'شجرة المهارات (Skills Tree)': 'Skills tree',
    'AL SAEB CRM — شجرة المهارات': 'AL SAEB CRM — Skills tree',
    'سجّل دخولك عشان تشوف مهاراتك': 'Log in to see your skills',
    'لا توجد مهارات بعد': 'No skills yet',
    'طوّر مهاراتك واتفتحلك مستويات جديدة كل ما تشتغل أكتر':
      'Level up your skills and unlock new tiers the more you work',
    'افتح مهارات تزوّد مكاسبك من الشغل': 'Unlock skills that boost what you earn from your work',
    '✨ فتحت مهارة جديدة!': '✨ New skill unlocked!',
    '🎯 فروع المهارة': '🎯 Skill branches',
    'أكمل فرع وخد كافأة إضافية': 'Complete a branch for a bonus reward',
    'يتطلب مهارة سابقة 🔒': 'Requires a previous skill 🔒',
    'المستوى المطلوب': 'Required level',
    'XP المطلوب': 'Required XP',
    'XP بونس': 'Bonus XP',
    'مستوى 1': 'Level 1',
    '🎁 احصل على الكافأة': '🎁 Claim the reward',
    '🎁 احصل على المكافأة': '🎁 Claim the reward',
    '🎁 الكافآت:': '🎁 Rewards:',
    'فرع الإتقان (XP)': 'Mastery branch (XP)',
    'فرع الاجتماعات': 'Meetings branch',
    'فرع الصفقات': 'Deals branch',
    'فرع الصفقات الكبيرة': 'Big deals branch',
    'فرع المكالمات': 'Calls branch',
    'فرع واتساب': 'WhatsApp branch',
    '🎯 الصيد': '🎯 Hunting',
    '🙌 الاجتماعي': '🙌 Social',
    '📅 الموسم النشِط': '📅 Active season',
    'شارك بالشغل وابدأ تجمع نقاط الموسم!': 'Join in and start collecting season points!',
    '🌙 موسم رمضان': '🌙 Ramadan season',
    'كل نقاط الخبرة بالضعف طوال الشهر الكريم — اقفل صفقاتك دلوقتي!':
      'Double XP all through the holy month — close your deals now!',
    '☀️ تحدي الصيف': '☀️ Summer challenge',
    'كوينز أكتر على كل إجراء خلال يونيو–أغسطس.': 'More coins on every action from June to August.',
    '🎉 ختام السنة': '🎉 Year-end finale',
    'سباق نهاية السنة — أعلى نقاط في ديسمبر تكسب جوايز.':
      'Year-end race — the highest scores in December win prizes.',
    'ابعت 10 رسائل': 'Send 10 messages',
    'ابعت 50 رسالة': 'Send 50 messages',
    'اعمل 10 مكالمات': 'Make 10 calls',
    'احجز 5 اجتماعات': 'Book 5 meetings',
    'احجز 20 اجتماع': 'Book 20 meetings',
    'اقفل صفقة واحدة': 'Close one deal',
    'اقفل صفقة 1 مليون+': 'Close a 1M+ deal',
    'اقفل صفقة 1M+': 'Close a 1M+ deal',
    'أول صفقة': 'First deal',
    'أول لقاء': 'First meeting',
    'أول مكالمات': 'First calls',
    '✨ أساسي': '✨ Basic',
    '🔥 دافي': '🔥 Warm',

    /* ─────────── الألقاب ─────────── */
    'متدرب': 'Trainee',
    'باحث': 'Seeker',
    'محترف': 'Professional',
    'خبير': 'Expert',
    'نخبة': 'Elite',
    'الأسطورة': 'The legend',
    'بائع نجم': 'Star seller',
    'نجم المبيعات': 'Sales star',
    'ملك المبيعات': 'Sales king',
    'ملك المتابعة': 'Follow-up king',
    'صوت المبيعات': 'Voice of sales',
    'صياد ليدز': 'Lead hunter',
    'صائد الصفقات الكبيرة': 'Big-deal hunter',
    'مُغلِق صفقات': 'Deal closer',
    'أسطورة الإغلاق': 'Closing legend',
    'أسطورة الواتساب': 'WhatsApp legend',
    'ساحر الواتساب': 'WhatsApp wizard',
    'سيد الإقناع': 'Master of persuasion',
    'سيد المكالمات': 'Master of calls',
    'دبلوماسي المبيعات': 'Sales diplomat',
    'بانِي علاقات': 'Relationship builder',
    'مُتّصل محترف': 'Pro caller',
    'مُراسِل مبتدئ': 'Rookie messenger',
    'مُراسِل نشط': 'Active messenger',
    'محترف الاجتماعات': 'Meetings pro',
    'منظّم لقاءات': 'Meeting organiser',

    /* ─────────── الحضور ─────────── */
    'إجمالي الساعات': 'Total hours',
    'إجمالي أيام الحضور': 'Total attendance days',

    /* ─────────── صفحة الهبوط: العناوين ─────────── */
    'AL SAEB CRM — UI/UX PRO MAX | أول CRM عقاري بنظام RPG والذكاء الاصطناعي':
      'AL SAEB CRM — UI/UX PRO MAX | The first real-estate CRM with an RPG system and AI',
    'أول CRM عقاري بنظام ألعاب RPG و3 بوتات واتساب':
      'The first real-estate CRM with an RPG game system and 3 WhatsApp bots',
    'CRM عقاري كامل + محرك حوافز ألعاب RPG': 'A complete real-estate CRM + an RPG incentive engine',
    'AL SAEB ليس مجرد CRM تقليدي. إنه نظام متكامل يرد على عملائك عبر الواتساب فوراً، يحلل ميزانياتهم، يرشح الوحدات المناسبة، يحولهم للسيلز ويذكرهم كل 15 دقيقة، بينما تحول أنت المبيعات للعبة ممتعة تزيد إنتاجية فريقك.':
      'AL SAEB is not just another CRM. It is a complete system that answers your clients on WhatsApp instantly, analyses their budgets, recommends the right units, hands them to sales and reminds them every 15 minutes — while you turn selling into a game that lifts your team’s productivity.',
    'المشكلة والحل': 'The problem & the solution',
    'المميزات': 'Features',
    'المميزات وقوة الـ RPG': 'Features & the power of RPG',
    'الأسعار': 'Pricing',
    'باقات الأسعار': 'Pricing plans',
    'أسئلة شائعة': 'FAQ',
    'إجابات عن أكثر ما يسأل عنه المدراء': 'Answers to what managers ask most',
    'حاسبة العائد': 'ROI calculator',
    'حاسبة العائد والإنتاجية': 'ROI & productivity calculator',
    'احسب توفيرك وحجم أرباحك': 'Calculate your savings and your profit',
    'احسب كم ستوفر وكم صفقة إضافية ستحققها':
      'Work out how much you will save and how many extra deals you will close',
    'حرك المؤشرات أدناه لتكتشف العائد المتوقع على الاستثمار عند استخدام AL SAEB CRM.':
      'Move the sliders below to see the expected return on investment with AL SAEB CRM.',
    'عدد موظفي المبيعات (السيلز):': 'Number of sales agents:',
    'متوسط قيمة عمولة الصفقة:': 'Average deal commission:',
    'زيادة سرعة استجابة السيلز مع المتابعة': 'Faster agent response with follow-up',
    'زيادة مقدرة في الأرباح الشهرية': 'Estimated increase in monthly profit',
    'صفقات إضافية محتملة شهرياً بالمتابعة': 'Potential extra deals per month from follow-up',
    'ساعة عمل يوفرها الذكاء الاصطناعي شهرياً': 'Work hours saved by AI each month',
    '🇦🇪 AED (درهم)': '🇦🇪 AED (dirham)',
    '🇪🇬 EGP (جنيه)': '🇪🇬 EGP (pound)',

    /* ─────────── صفحة الهبوط: المشكلة ─────────── */
    'الـ CRM التقليدي مشكلته الأساسية: السيلز مش بيستخدمه!':
      'The core problem with a traditional CRM: agents simply do not use it!',
    'بيانات مفقودة وتشتت': 'Lost, scattered data',
    'السيلز بيتكلم على الواتساب الشخصي ولا يسجل البيانات، وتقارير الإدارة بتكون مبنية على خيال.':
      'Agents chat on their personal WhatsApp and never log anything, so management reports are built on guesswork.',
    'الليدات بتموت من تأخر الرد': 'Leads die from slow replies',
    'العميل بيسأل على الواتساب وينتظر بالساعات، فيشتري من شركة منافسة ردت عليه في دقيقتين.':
      'A client asks on WhatsApp and waits for hours, then buys from a competitor who replied in two minutes.',
    'غياب الحافز والروتين القاتل': 'No motivation, deadly routine',
    'إدخال البيانات بيكون عبء ثقيل، وبدون تحفيز ومنافسة يومية يقل شغف فريق المبيعات.':
      'Data entry becomes a burden, and without daily motivation and competition the team loses its drive.',
    'وعد مرفوض من غير سبب': 'A promise turned down for no reason',
    'نظامك الذكي بيقفل الصفقات 24/7.': 'Your smart system closes deals 24/7.',

    /* ─────────── صفحة الهبوط: المميزات ─────────── */
    'نقاط XP وعملات Coins': 'XP points & coins',
    'نقاط XP، مستويات، متجر مكافآت، وعالم 3D': 'XP, levels, a rewards store and a 3D world',
    'كل مكالمة، رسالة، اجتماع، وسطح صفقة يمنح السيلز نقاطاً لشراء مكافآت من متجر الشركة.':
      'Every call, message, meeting and closed deal earns the agent points to spend in the company store.',
    'حوّل بيئة العمل اليومية لربح النقاط والمستويات والتنافس الممتع.':
      'Turn the daily grind into points, levels and friendly competition.',
    'مسارات تطوير (Closer, Hunter, Social) تمنح الموظف قدرات ومضاعفات نقاط حصرية.':
      'Progression paths (Closer, Hunter, Social) give each agent exclusive perks and point multipliers.',
    'عالم 3D تفاعلي وشوارع دبي': 'An interactive 3D world and the streets of Dubai',
    'بيئة 3D مبنية بـ Three.js للموظفين يتجولون فيها ويعرضون الإنجازات والـ Leaderboards.':
      'A 3D environment built with Three.js where the team walks around and shows off achievements and leaderboards.',
    'فريق البوتات والذكاء الاصطناعي': 'The bot & AI team',
    'البوتات والذكاء': 'Bots & AI',
    'منظومة ذكاء اصطناعي متكاملة ترد على العميل، تفهم طلباته، وترشح وحداتك العقارية فوراً.':
      'A complete AI stack that answers the client, understands what they want and recommends your units instantly.',
    '3 بوتات واتساب تعمل كفريق مبيعات كامل': '3 WhatsApp bots working as a full sales team',
    '3 بوتات واتساب ذكية (خالد، يوسف، سارة)': '3 smart WhatsApp bots (Khaled, Youssef, Sarah)',
    'خالد — البوت الموجّه': 'Khaled — the routing bot',
    'يستقبل أي محادثة واردة، يحدد لغة العميل تلقائياً، يحلل مشاعره ونوع استفساره، ويوجه المحادثة فوراً للبوت أو الموظف المختص.':
      'Receives every incoming chat, detects the client’s language, reads their sentiment and intent, and routes the conversation to the right bot or agent instantly.',
    'يوسف — بوت المبيعات العقارية': 'Youssef — the real-estate sales bot',
    'يتحدث مع العميل، يفهم ميزانيته والمنطقة والنوع، يرشح له العقارات المناسبة من مخزونك، يرسل الـ Brochures، وينشئ الليد في الـ CRM.':
      'Talks to the client, learns their budget, area and property type, recommends matching units from your stock, sends the brochures and creates the lead in the CRM.',
    'سارة — بوت التوظيف و HR': 'Sarah — the recruitment & HR bot',
    'تستقبل السير الذاتية عبر الواتساب، تقرأ ملفات الـ PDF والتسجيلات الصوتية، تقيّم الخبرات العقارية، وتسجل المتقدم كـ qualified تلقائياً.':
      'Receives CVs over WhatsApp, reads PDFs and voice notes, assesses real-estate experience and marks the applicant as qualified automatically.',
    'محرك التصعيد وتنبيه السيلز': 'Escalation engine & agent alerts',
    'محرك التصعيد وتنبيهات السيلز بـ الواتساب': 'Escalation engine & agent alerts over WhatsApp',
    'إرسال تنبيه واتساب للسيلز فور وصول الليد، وتذكيره كل 15 دقيقة وسحب الليد عند الإهمال.':
      'Sends the agent a WhatsApp alert the moment a lead lands, reminds them every 15 minutes and pulls the lead back if it is neglected.',
    'تأهيل ليدات وتفاعل تلقائي على الواتساب': 'Lead qualification and automatic WhatsApp engagement',
    'إدارة العقارات والعملاء والصفقات': 'Manage properties, clients and deals',
    'إدارة عقارات ومشاريع Off-plan': 'Manage properties and off-plan projects',
    'قواعد بيانات المطورين والوحدات والعروض القابلة للمشاركة الفورية مع العملاء.':
      'Databases of developers, units and offers you can share with clients instantly.',
    'تطبيق الموبايل وبرنامج الويندوز': 'Mobile app & Windows program',
    'تطبيق موبايل وبرنامج ويندوز': 'Mobile app & Windows program',
    'تطبيق أصلي لـ iOS/Android وبرنامج سطح مكتب لمتابعة العمل والـ GPS Check-in.':
      'Native iOS/Android apps and a desktop program for tracking work and GPS check-in.',
    'تقارير المبيعات والحضور بـ GPS': 'Sales and GPS attendance reports',
    'الوكيل الذكي «صائب» للإجابة والتقرير': 'The “Saeb” AI agent for answers and reports',
    'دعم كامل للعربية والإنجليزية تلقائياً': 'Full Arabic and English support, automatically',
    'سيرفر خاص وشبكة Dual-DB منفصلة': 'A private server and a separate dual-DB setup',
    'علامة تجارية خاصة White-label': 'White-label branding',
    'دعم فني وتدريب مباشر للموظفين 24/7': '24/7 support and live training for your team',
    'إعداد ونقل البيانات مجاناً بالكامل': 'Setup and data migration completely free',
    'بوتات مخصصة بشخصيات وقواعد عملك': 'Custom bots with your own personas and business rules',
    'تعدد حسابات الواتساب بـ QR Code': 'Multiple WhatsApp accounts via QR code',
    'ربط رقم واتساب واحد للشركة': 'Connect one company WhatsApp number',
    'الـ CRM كامل + نظام النقاط والـ RPG': 'The full CRM + the points and RPG system',
    'فريق مبيعاتك': 'your sales team',

    /* ─────────── صفحة الهبوط: الباقات ─────────── */
    'اشتراكات مرنة تضمن أعلى عائد على الاستثمار': 'Flexible plans built for the best return on investment',
    'اختر العملة المناسبة لشركتك وطريقة الدفع (سنوي أو شهري).':
      'Pick the currency that suits your company and how you pay (yearly or monthly).',
    'اختر هذه الباقة': 'Choose this plan',
    'الأكثر شعبية وقيمة 🔥': 'Most popular and best value 🔥',
    'Core (البداية)': 'Core (starter)',
    'AI Suite (الذكاء الكامل)': 'AI Suite (full AI)',
    'AI Suite (الذكاء الكامل والبوتات)': 'AI Suite (full AI and bots)',
    'Enterprise (الشركات الكبيرة)': 'Enterprise (large companies)',
    'للشركات والمكاتب العقارية الصغرى حتى 5 مستخدمين.':
      'For small real-estate offices with up to 5 users.',
    'للشركات المتوسطة حتى 15 مستخدم التي تريد الأتمتة الكاملة.':
      'For mid-sized companies up to 15 users that want full automation.',
    'للشركات والمطورين العقاريين من 16+ مستخدم.':
      'For companies and developers with 16+ users.',
    'كل مميزات باقة Core': 'Everything in Core',
    'كل مميزات AI Suite بلا حدود': 'Everything in AI Suite, without limits',
    'دفع سنوي': 'Yearly billing',
    'دفع شهري': 'Monthly billing',
    'توفير 20%': 'Save 20%',
    'شهرياً (حسب الاتفاق)': 'per month (as agreed)',
    'شهرياً (دفع شهري)': 'per month (billed monthly)',
    'شهرياً (عند الاشتراك السنوي)': 'per month (billed yearly)',
    'عرض الباقات والأسعار': 'See plans and pricing',

    /* ─────────── صفحة الهبوط: الأسئلة الشائعة ─────────── */
    'كيف يضمن السيستم استخدام السيلز له؟': 'How does the system make sure agents actually use it?',
    'بفضل محرك الألعاب RPG! يكسب الموظف نقاطاً وعملات على كل مكالمة ومتابعة وتسجيل صفقة، ويمكنه صرفها في متجر الشركة لمكافآت حقيقية، بالإضافة للتنافس المباشر على الـ Leaderboard.':
      'Thanks to the RPG engine. Agents earn points and coins for every call, follow-up and logged deal, spend them in the company store on real rewards, and compete live on the leaderboard.',
    'هل بيانات عملائنا محمية وأمنة؟': 'Is our client data protected and secure?',
    'بالتأكيد، كل شركة تملك قاعدة بيانات معزولة تماماً مع تشفير SSL وحصانة من ثغرات SQL/XSS وسجل تدقيق كامل (Audit Logs).':
      'Absolutely. Each company gets a fully isolated database with SSL encryption, protection against SQL/XSS attacks and a complete audit log.',
    'هل نحتاج سرفر خاص أو تجهيزات تقنية لربط السيستم؟':
      'Do we need our own server or any technical setup?',
    'لا، السيستم يعمل سحابياً بالكامل (Cloud-based). كل ما تحتاجه هو مسح رمز QR لربط واتساب شركتك، ويمكنك البدء في العمل خلال نفس اليوم.':
      'No — the system is fully cloud-based. All you need is to scan a QR code to connect your company WhatsApp, and you can start the same day.',
    'هل يمكن نقل بيانات عملاءنا الحالية من Excel؟':
      'Can we migrate our existing client data from Excel?',
    'نعم، نوفر أداة استيراد واستخراج فائقة السرعة مع تنظيف تلقائي لحذف التكرارات ومنع استيراد الأرقام التالفة.':
      'Yes. We provide a very fast import/export tool with automatic cleaning that removes duplicates and blocks invalid numbers.',
    'ليد للسيستم؟ هيتشالوا من عندك.': 'leads into the system? We will handle that for you.',

    /* ─────────── صفحة الهبوط: الديمو والتذييل ─────────── */
    'جاهز لمضاعفة مبيعات فريقك العقاري؟': 'Ready to double your real-estate team’s sales?',
    'احجز جلسة عرض تفاعلي (Demo) مدتها 20 دقيقة، ونضمن لك تجهيز النظام لشركتك خلال أيام.':
      'Book a 20-minute live demo and we will have the system ready for your company within days.',
    'احجز ديمو الآن': 'Book a demo now',
    'احجز ديمو مجاني (20 دقيقة)': 'Book a free demo (20 minutes)',
    'احجز ديمو مجاني لـ AL SAEB CRM': 'Book a free AL SAEB CRM demo',
    'احجز ديمو واشترك': 'Book a demo and subscribe',
    'اطلب ديمو': 'Request a demo',
    'أدخل بياناتك وسنتواصل معك فوراً لتجهيز النسخة التجريبية.':
      'Enter your details and we will contact you right away to set up your trial.',
    'الاسم الكريم:': 'Your name:',
    'مثال: أحمد محمود': 'e.g. Ahmed Mahmoud',
    'رقم الواتساب / الهاتف:': 'WhatsApp / phone number:',
    'اسم الشركة / المكتـب العقاري:': 'Company / real-estate office name:',
    'اسم شركتك العقارية': 'Your real-estate company name',
    'الباقة المهتم بها:': 'Plan you are interested in:',
    'تأكيد طلب الديمو عبر الواتساب 🚀': 'Confirm the demo request on WhatsApp 🚀',
    'تحدث معنا على الواتساب 💬': 'Chat with us on WhatsApp 💬',
    'تواصل معنا الآن': 'Contact us now',
    'أرغب في طلب ديمو وتجربة باقة': 'I would like to request a demo and try the plan',
    'تجربة مجانية 14 يوماً · بدون بطاقة ائتمان · تشغيل كامل خلال 5 أيام عمل':
      '14-day free trial · no credit card · fully live within 5 working days',
    'دخول النظام (/admin)': 'System login (/admin)',
    'AL SAEB CRM · جميع الحقوق محفوظة': 'AL SAEB CRM · All rights reserved',
    'لـ AL SAEB CRM.': 'for AL SAEB CRM.',
    'عرض عقاري — AL SAEB': 'Property offer — AL SAEB',
    'AL SAEB Real Estate — هذا العرض للاطلاع ولا يُعد عقداً ملزماً':
      'AL SAEB Real Estate — this offer is for information only and is not a binding contract',

    /* ─────────── سياسة الخصوصية ─────────── */
    'سياسة الخصوصية — تطبيق مسيّد CRM': 'Privacy policy — Musayyad CRM',
    'تشغّل شركة مسيّد العقارية تطبيق مسيّد CRM ("التطبيق")، وهو أداة عمل داخلية لمندوبي المبيعات. توضّح هذه السياسة البيانات التي يتعامل معها التطبيق وكيفية استخدامها.':
      'Musayyad Real Estate operates the Musayyad CRM app (“the app”), an internal working tool for sales agents. This policy explains what data the app handles and how it is used.',
    '١. البيانات التي نجمعها': '1. Data we collect',
    '٢. كيف نستخدم البيانات': '2. How we use the data',
    '٣. مشاركة البيانات': '3. Data sharing',
    '٤. أمان البيانات': '4. Data security',
    '٥. الاحتفاظ بالبيانات': '5. Data retention',
    '٦. حقوقك': '6. Your rights',
    '٧. التواصل': '7. Contact',
    'بيانات الحساب:': 'Account data:',
    'بيانات العمل:': 'Work data:',
    'بيانات الجهاز:': 'Device data:',
    'الاسم والبريد الإلكتروني والدور الوظيفي، لتسجيل الدخول وتحديد هويتك داخل الشركة.':
      'Name, email address and job role — used to sign you in and identify you inside the company.',
    'العملاء المحتملون وجهات الاتصال والملاحظات والمكالمات وإجراءات واتساب والاجتماعات والصفقات التي تنشئها ضمن عملك.':
      'Leads, contacts, notes, calls, WhatsApp actions, meetings and deals you create as part of your work.',
    'رمز الإشعارات لإرسال تنبيهات العمل إليك.': 'A notification token used to send you work alerts.',
    'تُستخدم البيانات فقط لتشغيل نظام إدارة العملاء: إدارة العملاء المحتملين وتتبّع نشاط المبيعات وإرسال الإشعارات وتشغيل ميزات التحفيز (النقاط والمستويات ولوحة الصدارة). لا نبيع بياناتك ولا نستخدمها للإعلانات.':
      'The data is used only to run the CRM: managing leads, tracking sales activity, sending notifications and powering the motivation features (points, levels and the leaderboard). We do not sell your data and we do not use it for advertising.',
    'تُخزَّن البيانات على خوادمنا الخاصة، وتُشارَك فقط مع المديرين والمشرفين المصرّح لهم داخل الشركة. لا نشارك البيانات الشخصية مع أطراف خارجية إلا لمزوّدي الخدمات اللازمين لتشغيل التطبيق (مثل خدمة إرسال الإشعارات) أو حين يقتضي القانون ذلك.':
      'Data is stored on our own servers and shared only with authorised managers and supervisors inside the company. We do not share personal data with outside parties except service providers needed to run the app (such as the notification service) or where the law requires it.',
    'الوصول محميّ بتسجيل دخول موثّق واتصالات مشفّرة (HTTPS) وصلاحيات حسب الدور الوظيفي.':
      'Access is protected by authenticated login, encrypted connections (HTTPS) and role-based permissions.',
    'يُحتفظ ببيانات العمل طوال فترة نشاط حسابك، ويمكن حذف الحساب وبياناته الشخصية عند الطلب.':
      'Work data is kept for as long as your account is active; the account and its personal data can be deleted on request.',
    'يمكنك طلب الاطلاع على بياناتك الشخصية أو تصحيحها أو حذفها عبر مراسلتنا على البريد أدناه.':
      'You can ask to see, correct or delete your personal data by emailing us at the address below.',
    'لأي استفسار بخصوص الخصوصية:': 'For any privacy enquiry:',
    'آخر تحديث: 20 يوليو 2026': 'Last updated: 20 July 2026',
  });
})();
