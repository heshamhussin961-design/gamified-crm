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
  });
})();
