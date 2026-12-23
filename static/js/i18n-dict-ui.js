/* ══════════════════════════════════════════════════════════════
 *  i18n-dict-ui.js — الدفعة التالتة من ترجمة الواجهة (AR→EN)
 * ══════════════════════════════════════════════════════════════
 *  مصدرها `node tools/i18n_audit.js` — بيفتح كل شاشة بمتصفح حقيقي
 *  في الوضع الإنجليزي، وبيلقط أي حرف عربي فاضل في الـDOM (نصوص +
 *  placeholder/title/aria-label + option). يعني كل مدخل هنا نص
 *  **المستخدم شافه فعلاً** بالعربي وهو مفتّح إنجليزي.
 *
 *  ⚠️ الأسماء والبيانات (أسماء عملاء، عناوين ملفات مرفوعة، تصنيفات
 *  المصاريف المستوردة من إكسل، ملخّصات البوت) **مش هنا** — دي محتوى
 *  بيكتبه المستخدم ومالوش ترجمة. مستثناة في
 *  `scripts/i18n_data_allowlist.json`.
 *
 *  النصوص اللي جوّاها رقم أو اسم متغيّر مستحيل تبقى مدخل قاموس
 *  («🎯 ٥ حركة» و«🎯 ٦ حركة» مدخلين مختلفين) — دي قواعد regex في
 *  `static/js/i18n.js`.
 * ══════════════════════════════════════════════════════════════ */
(function () {
  window.I18N_AR_EN = window.I18N_AR_EN || {};
  Object.assign(window.I18N_AR_EN, {
    'استخدم تسجيل التحصيل لتعديل الرصيد': 'Use Record payment to adjust the balance.',
    'اعتمد الصفقة قبل تسجيل التحصيل': 'Approve the deal before recording payment.',
    'التحصيل للصفقات المعتمدة فقط': 'Payments require an approved deal.',
    'الصفقة اتعدلت من جهاز آخر، حدّث الصفحة وراجع الرصيد': 'The deal changed on another device. Refresh and check the balance.',
    'الصفقة عليها تحصيل مسجّل': 'A payment is already recorded for this deal.',
    'الصفقة عليها تحصيل مسجّل، استخدم الإلغاء بدل الحذف': 'This deal has payments. Cancel it to keep the payment history.',
    'الصفقة غير موجودة': 'Deal not found',
    'الصفقة ملغية': 'Deal cancelled',
    'الطلب اتسجّل قبل كده ببيانات مختلفة': 'This request was saved earlier with different details.',
    'العرض غير موجود': 'Offer not found',
    'القيد غير موجود': 'Entry not found',
    'الليد غير موجود': 'Lead not found',
    'المشروع غير موجود': 'Project not found',
    'تعذّر تأكيد الحفظ': 'Could not confirm the save.',
    'تعذّر تحميل التقرير': 'Could not load the report.',
    'تعذّر تنفيذ العملية المالية، حاول مرة أخرى': 'Could not complete this financial operation. Please try again.',
    'تقدر تعدّل صفقاتك المعلّقة فقط': 'You can only edit your own pending deals.',
    'حالة غير صالحة': 'Invalid status',
    'حدّث الصفحة وراجع الصفقة': 'Refresh and review the deal.',
    'راجع بيانات القيد': 'Check the entry details.',
    'راجع قيمة الصفقة والعمولة والبيانات المرتبطة': 'Check the deal amount, commission and linked records.',
    'راجع مبلغ الدفعة ورصيد العمولة وتاريخ التحصيل': 'Check the payment amount, commission balance and payment date.',
    'سجّل الإلغاء في طلب مستقل': 'Submit the cancellation separately.',
    'عدّل القيد من الصفقة المرتبطة': 'Edit the entry from its linked deal.',
    'غير مصرّح': 'Access denied',
    'قيد الصفقة بيتسجّل تلقائيًا': 'The deal entry is posted automatically.',
    'اختر عقار أو مشروع متاح بسعر محدد': 'Choose an available property or project with a price',
    'اختيار العقارات غير صالح': 'Invalid property selection',
    'تعذر تأكيد إرسال العرض': 'Could not confirm offer delivery',
    'تاريخ التحصيل': 'Collection date',
    'إلغاء الصفقة': 'Cancel deal',
    'سجل التحصيل': 'Collection history',
    'تاريخ العقد': 'Contract date',
    'المتبقي من العمولة': 'Commission outstanding',
    'المحصّل من العمولة': 'Commission collected',
    'العمولات المعتمدة': 'Approved commissions',
    'قيمة الصفقات المعتمدة': 'Approved deal value',
    'إلغاء الصفقة يستبعدها من الحسابات ويحفظ سجل التحصيل. هل تستمر؟': 'Cancellation excludes this deal from the accounts and keeps its collection history. Continue?',
    'ملخص': 'Summary',
    'إجمالي المبيعات': 'Total sales',
    'موافق عليها / مكتملة': 'Approved / completed',
    'صفقات الفترة': 'Deals in period',
    'بتوقيت دبي': 'Dubai time',
    'افتح في الواجهة الجديدة': 'Open in the new interface',
    'العرض منتهي': 'Offer expired',
    'سعر يبدأ من': 'Starting price',
    'تعذر التحقق من بيانات العرض': 'Could not verify the offer',
    'راجع التوفر والسعر قبل الإرسال': 'Check availability and price before sharing',
    "· اكتمل الرفع الخارجي": "· Offsite upload complete",
    "· الرفع الخارجي غير مؤكد": "· Offsite upload unconfirmed",
    "· لم يكتمل الرفع الخارجي": "· Offsite upload incomplete",
    "الإرسال غير مؤكد": "Send status unknown",
    "لم تُرسل": "Not sent",

    "المسؤول": "Owner",
    "اضغط للترتيب": "Click to sort",

    /* ── شريط قياس الوكيل (سبتمبر ٩) ── */
    '⚠️ صفر استخدام آخر ٧ أيام': '⚠️ Zero use in the last 7 days',
    'سؤال ·': 'questions ·',
    'مستخدم ·': 'users ·',
    '% نجاح ·': '% success ·',
    'ث وسيط': 's median',

    /* ── قفل الصفقة (اتوصّل بمسار المكافأة — سبتمبر ٩) ── */
    '🎉 تم قفل الصفقة': '🎉 Deal closed',
    '🎉 صفقة مقفولة · +': '🎉 Deal closed · +',
    'قيمة الصفقة (اكتب 0 لو مش عارفها دلوقتي):':
      'Deal value (enter 0 if you do not know it yet):',

    /* ── قايمة شغل النهاردة · مؤقّت المتابعة · لوحة الأوامر · التراجع ──
       (اتضافوا مع الشغل ده — شوف tests/test_me_today.py وأخواتها) */
    'أي مكالمة أو رسالة أو تغيير حالة بيلغي المؤقّت.': 'Any call, message, or status change cancels the timer.',
    'اترجع ↩️': 'Undone ↩️',
    'اتعيّنوا ليك ومفيش أي تواصل': 'Assigned to you with no contact yet',
    'اسهم لأعلى وأسفل للتنقل · Enter للفتح · Esc للخروج': 'Arrow keys to move · Enter to open · Esc to close',
    'اكتب اسم شاشة، أو اسم أو رقم عميل': 'Type a screen name, or a client name or number',
    'اكتب اسم شاشة، أو اسم أو رقم عميل...': 'Type a screen name, or a client name or number...',
    'المدة خلصت': 'Time is up',
    'بحث سريع (Ctrl+K)': 'Quick search (Ctrl+K)',
    'بحث سريع، اختصار كنترول كاف': 'Quick search, shortcut Control K',
    'بحث وتنقل سريع': 'Quick search and navigation',
    'تراجع': 'Undo',
    'تراجع عن:': 'Undo:',
    'دي قايمة شغلك النهاردة': 'This is your work for today',
    'راكدة من ٣ أيام': 'Idle for 3 days',
    'شاشة': 'Screen',
    'شغّالة بس مفيش أي تحديث': 'Active but with no updates',
    'فاضل': 'Left',
    'فشل ضبط المؤقّت': 'Could not set the timer',
    'قرب يتسحب منك': 'About to be taken from you',
    'كل ليدزك متابَعة. تقدر تبدأ من الليدز الجديدة.': 'All your leads are followed up. You can start with the new ones.',
    'لسه ماتكلمتش معاهم': 'Not contacted yet',
    'لو المدة خلصت من غير أي أكشن على الليد، النظام بيسحبه منك ويعيّنه لموظف تاني.': 'If the time runs out with no action on the lead, the system takes it from you and assigns it to someone else.',
    'مؤقّت المتابعة خلص أو باقي أقل من ٢٤ ساعة': 'Follow-up timer expired or under 24 hours left',
    'مفيش حاجة متأخرة عليك': 'Nothing overdue',
    'مفيش مؤقّت': 'No timer',
    'مفيش نتيجة': 'No results',
    'إلغاء المؤقّت': 'Cancel timer',
    '⏰ المؤقّت اتظبط': '⏰ Timer set',
    '⏰ المؤقّت اتلغى': '⏰ Timer cancelled',
    '⏰ مؤقّت المتابعة': '⏰ Follow-up timer',
    '⚠️ مقدرناش نحمّل قايمة النهاردة. جرّب تعمل تحديث للصفحة.': '⚠️ Could not load today’s list. Try refreshing the page.',
    '📌 شغل النهاردة': '📌 Today’s work',
    '🗑️ الحقل المخصص اتمسح': '🗑️ Custom field deleted',
    '🗑️ السيلز الخارجي اتمسح': '🗑️ External sales entry deleted',
    '🗑️ الليد اتمسح': '🗑️ Lead deleted',
    '🗑️ المستند اتمسح': '🗑️ Document deleted',
    '🗑️ الملاحظة اتمسحت': '🗑️ Note deleted',
    '🗑️ قاعدة التدوير اتمسحت': '🗑️ Rotation rule deleted',

    /* ── الشريط العلوي والجانبي (بيظهروا على كل شاشة) ── */
    'اضغط لعرض التفاصيل': 'Click to view details',
    'شات الفريق': 'Team chat',
    'التحويل للوضع الفاتح': 'Switch to light mode',
    'التحويل للوضع الداكن': 'Switch to dark mode',
    'طي القايمة الجانبية': 'Collapse sidebar',
    'فتح القايمة الجانبية': 'Expand sidebar',
    'اسأل صائب...': 'Ask Saeb...',
    'اسأل صائب': 'Ask Saeb',
    '🔍 بحث بالاسم أو صاحب الملف...': '🔍 Search by name or file owner...',
    'تفعيل أو إيقاف التوزيع التلقائي': 'Enable or disable auto-distribution',
    'اسحب ليدز الإعلانات من فيسبوك دلوقتي': 'Pull ad leads from Facebook now',

    /* ── فلاتر الفترة ── */
    'كل الفترات': 'All time',
    'آخر سنة': 'Last year',
    'الفترة:': 'Period:',
    'الفترة بتأثر على التقارير اللي ليها تاريخ بس':
      'The period only affects reports that have dates',

    /* ── الليدز ── */
    'تيلي سيلز': 'Telesales',
    'إعلان فيسبوك': 'Facebook ad',
    'تأهيل واتساب': 'WhatsApp qualification',
    'ليدز مش مخصّصة لحد — في أرشيف الليدز':
      'Leads not assigned to anyone — in the lead archive',
    'الليدز حسب الحالة': 'Leads by status',

    /* ── الإعلانات / حملات فيسبوك ── */
    'حملات فيسبوك المباشرة': 'Live Facebook campaigns',
    /* ⚠️ الفاصلة هنا عربية (،) زي ما هي في القالب بالظبط. لو اتكتبت
       لاتينية (,) المفتاح مابيطابقش وبيفضل السطر عربي — القاموس
       بيقارن قبل ما القواعد التجميلية تحوّل الفاصلة. */
    'حملاتك الحقيقية على فيسبوك — شغّل، أوقف، اعمل نسخة، أو احذف. الفلوس حقيقية ⚠️':
      'Your real Facebook campaigns — resume, pause, duplicate or delete. This is real money ⚠️',
    'التتبّع اليدوي (ميزانية / ليدز محلية)':
      'Manual tracking (budget / local leads)',
    'جدول تكتب فيه حملاتك يدويًا لمتابعة الميزانية وتكلفة الليد داخليًا. منفصل عن حملات فيسبوك الحقيقية اللي فوق.':
      'A table where you log campaigns manually to track budget and cost per lead internally. Separate from the real Facebook campaigns above.',
    'اعمل حملة جديدة زي دي (موقوفة)': 'Duplicate this campaign (paused)',
    'تشغيل الحملة على فيسبوك': 'Resume the campaign on Facebook',
    'إيقاف الحملة على فيسبوك': 'Pause the campaign on Facebook',
    '📄 نسخة': '📄 Duplicate',
    '▶️ تشغيل': '▶️ Resume',
    '⏸️ إيقاف': '⏸️ Pause',
    '⬇️ سحب ليدز فيسبوك': '⬇️ Pull Facebook leads',
    '🔄 تحديث': '🔄 Refresh',

    /* ── واتساب والبوت ── */
    'محادثات واتساب': 'WhatsApp conversations',
    'تكلفة المحادثة': 'Cost per conversation',
    '🤖 البوت بيرد': '🤖 Bot is replying',
    '🔇 وقّف الرد': '🔇 Mute replies',
    '🔊 رجّع الرد': '🔊 Unmute replies',
    'صاحب الرقم': 'Number owner',

    /* ── الفريق وملفات الموظفين ── */
    'مندوب': 'Agent',
    'صاحب الملف': 'File owner',
    'ملف الموظف الكامل — فيه المستندات الشخصية المحمية':
      'Full employee file — contains protected personal documents',
    '🔒 اطلب موافقة': '🔒 Request approval',
    '🗂️ اطلب من الكل يكمّل بياناته': '🗂️ Ask everyone to complete their data',
    '🗂️ البيانات الشخصية:': '🗂️ Personal data:',
    '🗂️ بياناته كاملة': '🗂️ Data complete',
    '🗂️ بياناتك الشخصية لسه ناقصة': '🗂️ Your personal data is still incomplete',
    'أكمل بياناتي الآن': 'Complete my data now',
    'لسه مدخلتش بياناتك — دوس': 'You have not entered your data yet — click',
    'فوق.': 'above.',
    '— بطاقة العمل': '— Business card',
    '— العقد': '— Contract',
    '— الإقامة': '— Residency',
    '— الهوية الإماراتية': '— Emirates ID',
    '— جواز السفر': '— Passport',
    '— الرخصة': '— Licence',
    'الموظفين والأداء': 'Employees and performance',

    /* ── التقارير ── */
    'الأداء الأسبوعي': 'Weekly performance',
    'التقرير الشامل': 'Master report',
    'مركز التقارير': 'Reports centre',
    'تقرير مفصّل لكل قسم — كل الصفوف وكل الأعمدة، PDF أو Excel':
      'A detailed report for every section — all rows and all columns, PDF or Excel',
    /* أسماء الأقسام جاية من /api/reports/sections — الباك إند
       بيبعتها بالعربي، والمحرّك بيترجمها في الـDOM */
    'المصروفات': 'Expenses',
    'المطورين': 'Developers',
    'الحضور': 'Attendance',
    'محادثات البوت': 'Bot conversations',
    'مشاريع على الخريطة': 'Projects on the map',

    /* ── نسخ الأجهزة / التحديث الإجباري ── */
    'نسخ الأجهزة': 'Device versions',
    'مين شايف آخر تحديث ومين لسه على تبويب قديم — آخر ساعة':
      'Who is on the latest build and who is still on an old tab — last hour',
    'حدّث الكل إجباري': 'Force refresh everyone',
    'على آخر نسخة': 'On the latest version',
    'على نسخة قديمة': 'On an old version',
    'النسخة المنشورة': 'Published version',
    '✅ محدّث': '✅ Up to date',

    /* ── الحسابات ── */
    '💰 عمولة:': '💰 Commission:',
    '🏢 رقم الشركة (مفيش صاحب)': '🏢 Company number (no owner)',

    /* ── وكيل الصائب ── */
    '🧹 محادثة جديدة': '🧹 New chat',

    /* ── الإعلانات ── */
    '📦 مؤرشفة': '📦 Archived',
    'يمسح ذاكرة المحادثة ويبدأ من جديد':
      'Clears the conversation memory and starts fresh',
    '💼 سجل طلبات التوظيف السابقة': '💼 Previous job applications',
    'افتح الإيجنتات الـ١١ ومحادثاتهم': 'Open the 11 agents and their chats',
    'المحادثات القديمة محفوظة؛ التشغيل الحالي ليوسف': 'Previous chats are preserved; Yusuf is the active assistant',
    'تصفير المحادثة هيمسح كل الرسائل والحالة ويرجّع العميل ليوسف من البداية — تمام؟': 'Resetting clears the conversation and restarts with Yusuf. Continue?',
    'خالد — سجل قديم': 'Khaled — archived history',
    'سارة — سجل قديم': 'Sara — archived history',
    'سجل المحادثات': 'Conversation history',
    'فريق الصائب': 'Al Saeb team',
    'مساعد مبيعات واتساب الصائب': 'Al Saeb WhatsApp sales assistant',
  });
})();
