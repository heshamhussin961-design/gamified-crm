/* ══════════════════════════════════════════════════════════════
 *  i18n-dict-extra.js — سدّ ثغرات الترجمة (AR→EN)
 * ══════════════════════════════════════════════════════════════
 *  نصوص واجهة كانت لسه بتظهر بالعربي في الوضع الإنجليزي (قِستها
 *  بزحف على كل الصفحات). بنضيفها للقاموس الموجود بدل ما نلمس الملف
 *  الكبير — إضافة بحتة، آمنة على المستخدمين الشغّالين.
 *
 *  ⚠️ الأسماء والبيانات (أسماء عملاء/مشاريع/موظفين) **مش هنا** —
 *  دي محتوى بيتكتب من المستخدم، مالوش ترجمة. الجداول دي للواجهة بس.
 * ══════════════════════════════════════════════════════════════ */
(function () {
  window.I18N_AR_EN = window.I18N_AR_EN || {};
  Object.assign(window.I18N_AR_EN, {
    'فلترة': 'Filter',
    'عرض النتائج': 'Show results',
    'تحويل لزميل': 'Transfer to colleague',
    'إرجاع للسيستم': 'Return to system',
    'صفوف في الصفحة:': 'Rows per page:',
    'ملفات الموظفين': 'Employee files',
    'سجل النشاط': 'Activity log',
    'رسائل': 'Messages',
    'ابعت': 'Send',
    // مرفقات صائب
    'ابعت صورة أو مستند': 'Send an image or document',
    '— هيتبعت مع سؤالك الجاي': '— will be sent with your next question',
    'الملف كبير — أقصى حجم ٥ ميجا': 'File too large — 5 MB maximum',
    'مقدرتش أقرا الملف': "Couldn't read the file",
    'صيانة': 'Maintenance',
    'متنوع': 'Misc',
    'ملفاتي': 'My files',
    '📎 ملفاتي': '📎 My files',
    'شات الوكيل': 'Agent chat',
    'جلسات': 'Sessions',
    'إجمالي الوقت': 'Total time',
    'آخر ظهور': 'Last seen',
    'مفيش حركات': 'No activity',
    'مفيش حركة في الفترة دي.': 'No activity in this period.',
    'مش متقيّم': 'Not rated',
    'قبل بداية التتبّع': 'Before tracking started',
    'عمره ما دخل': 'Never logged in',
    '⚠️ دخل من غير شغل': '⚠️ Logged in, no work',
    'الفريق:': 'Team:',
    'التنفيذ مفعّل': 'Execution enabled',
    'تمام': 'OK',
    'وريني مين': 'Show me who',
    'وزّع دفعة': 'Distribute a batch',
    'عندنا كام ليد؟': 'How many leads do we have?',
    'مين جه الشغل النهاردة؟': 'Who showed up today?',
    'فيه ليدز مامحدش لمسها من أسبوع؟': 'Any leads untouched for a week?',
    'الفلوس عاملة إيه؟': "How's revenue doing?",
    'مين شغّال ومين واقف؟': "Who's active and who's idle?",
    'اسحب الليدز الخاملة': 'Pull idle leads',
    'وقف السحب': 'Stop pulling',
    'صائب بيحكي شغله': 'Saeb narrates the work',
    '📡 صائب بيحكي': '📡 Saeb speaks',
    'صائب بيحكي': 'Saeb speaks',
    'وكيل AL SAEB': 'AL SAEB agent',
    'وكيل الصائب · موديل لغوي متاح': 'AlSaeb agent · language model available',
    'عدد النتائج: 0': 'Results: 0',
    'لا توجد إيرادات': 'No revenue',
    '+ ضيف موظف…': '+ Add employee…',
    '🔒 الفرق الخاصة': '🔒 Private teams',
    'اتشال من الفريق': 'Removed from team',
    'شيل من الفريق': 'Remove from team',
    'لسه مفيش أعضاء': 'No members yet',
    'ليدز أعضاء الفريق مايشوفهاش ولا يوزّع عليها غيرك.': 'Only you can see and assign leads of team members.',
    'اتعمل الفريق': 'Team created',
    'اتضاف للفريق': 'Added to team',
    'اتحذف الفريق': 'Team deleted',
    'حذف الفريق': 'Delete team',
    '+ فريق جديد': '+ New team',
    'اختار موظف': 'Choose an employee',
    '🎯 توزيع ليدز من المخزن': '🎯 Distribute leads from the pool',
    'الفريق كله بالتساوي': 'Whole team equally',
    'وزّع': 'Distribute',
    'بس': 'only',
    'ساخن': 'Hot',
    'المحاسبات': 'Accounting',
    'كل طرق الدفع': 'All payment methods',
    'مسح الفلاتر': 'Clear filters',
    'بيع سكندري': 'Secondary sale',
    'أي تفاصيل عن الإيراد (اختياري)': 'Any details about this revenue (optional)',
    'رافض': 'Rejected',
    'اتوزّعت الليدز ✅': 'Leads distributed ✅',
    'اكتب عدد الليدز': 'Enter the number of leads',
    'لا توجد مصروفات': 'No expenses',
    'لسه مفيش حملات': 'No campaigns yet',
    'اعمل أول حملة': 'Create the first campaign',
    '▲ ربح': '▲ Profit',
    '👁️ مين فتح العميل ده': '👁️ Who opened this lead',
    '👤 الموظف اللي عمل البيعة': '👤 Employee who made the sale',
    '🔒 الملف الشخصي متاح لصاحبه وللأدمن فقط.': '🔒 Profile visible to its owner and the admin only.',
    '(الاحتفاظ ٩٠ يوم)': '(90-day retention)',
    'آخر ٧ أيام': 'Last 7 days',
    'آخر ٣٠ يوم': 'Last 30 days',
    '— من المُرسل': '— by sender',
    '— من اللي اتفتح': '— by opener',
    '0 إجمالي': '0 total',
    'وارد 0 · صادر 0': 'In 0 · Out 0',
    'مين فتح النظام وقعد قد إيه وعمل إيه. اضغط على موظف لتفاصيله':
      'Who opened the system, how long they stayed, and what they did. Tap an employee for details.',
    'كل مندوب عمل إيه بالظبط، ورأي صائب فيه':
      "What each agent did exactly, and Saeb's take on it.",
    'ID المرتبط (اختياري — سيبها فاضية لو مش متأكد)':
      'Linked ID (optional — leave blank if unsure)',
    'رقم UUID بتاع الموظف/الليد/العقار بس — مش اسم ولا كلام.':
      "Only the UUID of the employee/lead/property — not a name or text.",
    'الحملة بتجمّع ليدز مصدر واحد — إعلان فيسبوك، أو مشروع، أو مع':
      'A campaign gathers leads from one source — a Facebook ad, a project, or a',
    'سجل النشاط 🔍': 'Activity log 🔍',
    'صائب': 'Saeb',
    '🧠 صائب:': '🧠 Saeb:',
    'تحديث ⟳': 'Refresh ⟳',
    '👥 كل الموظفين': '👥 All employees',
    'عندك': 'you have',
    '👁️ ده ملفك — تقدر تشوف بياناتك كاملة، والتعديل بيتم عن طريق':
      '👁️ This is your profile — you can see all your data; edits go through',
    'مين فتح النظام وقعد قد إيه وعمل إيه. اضغط على موظف لتفاصيله':
      'Who opened the system, how long they stayed and what they did. Tap an employee for details',
    'العميل': 'The client',
    'العميل (ليد)': 'The client (lead)',
    'رد العميل': 'Client reply',
    'رد عليها العميل': 'The client replied',
    'اسم العميل': 'Client name',
    '— اختر العميل —': '— Select client —',
    'رسالة للعميل (اختياري)': 'Message to client (optional)',
    'البيانات دي بتظهر للعميل في عروض العقارات اللي بتبعتها.':
      'This data is shown to the client in the property offers you send.',
    'اعمل عرض بمجموعة عقارات وابعته للعميل — واتابع فتحه ورده':
      'Build an offer with a set of properties and send it to the client — then track opens and replies',
    'رسائل': 'Messages',
    'مين فتح النظام وقعد قد إيه وعمل إيه. اضغط على موظف لتفاصيله الكاملة.':
      'Who opened the system, how long they stayed and what they did. Tap an employee for full details.',
    '👁️ ده ملفك — تقدر تشوف بياناتك كاملة، والتعديل بيتم عن طريق الإدارة.':
      '👁️ This is your profile — you can see all your data; edits are done through management.',
    'الحملة بتجمّع ليدز مصدر واحد — إعلان فيسبوك، أو مشروع، أو معرض — عشان تعرف أنهي مصدر بيجيب صفقات فعلاً.':
      'A campaign gathers leads from a single source — a Facebook ad, a project, or an exhibition — so you know which source actually brings deals.',
    'مالوش ولا ليد واحد. ده مش تقصير منه — ده شغل مامتوزّعش. لو هيفضل كده، وجوده في النظام بلا معنى.':
      "He has not a single lead. That's not his fault — it's unassigned work. If it stays this way, his presence in the system is meaningless.",
    'بياناتك الشخصية, إحصائياتك, ومهامك': 'Your personal data, stats, and tasks',
    'بياناتك الشخصية، إحصائياتك، ومهامك': 'Your personal data, stats, and tasks',
    'ليدز متاحة للكل — اختار اللي يعجبك واستلمه, ولو مش مناسب رجّعه للأرشيف':
      'Leads open to everyone — pick what you like and claim it; if it does not fit, return it to the archive',
    'ليدز متاحة للكل — اختار اللي يعجبك واستلمه، ولو مش مناسب رجّعه للأرشيف':
      'Leads open to everyone — pick what you like and claim it; if it does not fit, return it to the archive',
    'لسه مفيش مطوّرين مضافين. المطوّرين بيتضافوا تلقائيًا مع مشاريع الأوف بلان، أو من زرار الإضافة.':
      'No developers added yet. Developers are added automatically with off-plan projects, or from the add button.',
    'العقار ده موجود بالفعل في النظام (متزامن من Property Finder) ✅':
      'This property is already in the system (synced from Property Finder) ✅',
    'حصل عطل وإحنا بنعرض العقارات — حدّث الصفحة (Ctrl+Shift+R)، ولو فضل ابعت اللقطة للدعم.':
      'Something went wrong while rendering the properties — refresh the page (Ctrl+Shift+R); if it persists, send the screenshot to support.',
    '⏳ التجربة تنتهي خلال': '⏳ Trial ends in',
    'انتهت فترة التجربة': 'The trial period has ended',
    'بياناتكم محفوظة زي ما هي. كلّمونا وهنرجّع النظام يشتغل في دقايق.':
      'Your data is safe. Contact us and we will switch the system back on in minutes.',
    'إظهار كلمة السر': 'Show password',
    'إخفاء كلمة السر': 'Hide password',
    'الوحدة دي مالهاش إحداثيات على الخريطة': 'This unit has no map coordinates',
  });
})();
