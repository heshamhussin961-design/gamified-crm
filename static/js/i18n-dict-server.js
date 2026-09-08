/* ══════════════════════════════════════════════════════════════
 *  i18n-dict-server.js — رسايل السيرفر اللي بتظهر للمستخدم (AR→EN)
 * ══════════════════════════════════════════════════════════════
 *  القواميس التانية اتعملت من كود الواجهة. الملف ده مصدره مختلف:
 *  نصوص `error_response(...)` و`success_response(...)` في `app.py`.
 *  دي بتتبعت من الباك-إند وبتتعرض في التوست زي ما هي — يعني
 *  المستخدم الإنجليزي كان بيشوف رسالة عربية جاية من السيرفر
 *  حتى والواجهة كلها إنجليزي.
 *
 *  ⚠️ الرسايل اللي جوّاها قيمة متغيّرة (f-string زي «خطأ: {e}»)
 *  **مش هنا** — القاموس بيطابق العقدة كاملة، والقيمة بتغيّر النص.
 *  دي محتاجة قواعد في `static/js/i18n.js` أو تغيير في الباك-إند.
 * ══════════════════════════════════════════════════════════════ */
(function () {
  window.I18N_AR_EN = window.I18N_AR_EN || {};
  Object.assign(window.I18N_AR_EN, {

    /* ─── عام ─── */
    'غير موجود': 'Not found',
    'غير مصرّح': 'Not authorised',
    'نوع غير صحيح': 'Invalid type',
    'قيمة طويلة جداً': 'Value too long',
    'لا توجد بيانات للتحديث': 'No data to update',
    'مفيش بيانات للتحديث': 'No data to update',
    'يجب تحديد معرّفات للحذف': 'Select the records to delete',
    'يجب تحديد معرفات للحذف': 'Select the records to delete',
    'السبب مطلوب': 'A reason is required',
    'الملف مطلوب': 'A file is required',
    'URL غير صالح': 'Invalid URL',
    'رابط غير صالح': 'Invalid link',
    'entity_type غير صحيح': 'Invalid entity_type',
    'item_id مطلوب': 'item_id is required',
    'lead_id مطلوب': 'lead_id is required',
    'partner_id مطلوب': 'partner_id is required',
    'skill_key مطلوب': 'skill_key is required',
    'name و slug و ends_at مطلوبين': 'name, slug and ends_at are required',
    'to_employee و purchase_id مطلوبين': 'to_employee and purchase_id are required',
    "action لازم يكون 'decline' أو 'cancel'": "action must be 'decline' or 'cancel'",
    'النتيجة مطلوبة، وواحدة من:': 'A result is required, one of:',

    /* ─── الليدز ─── */
    'الليد غير موجود': 'Lead not found',
    'الليد مش موجود': 'Lead not found',
    'الليدز مش موجودة': 'Leads not found',
    'الليد ده مش متاح ليك — اطلب من الأدمن يعيّنه لك':
      'This lead is not available to you — ask an admin to assign it',
    'الليد ده مش متعيّن ليك — اطلب من الأدمن يعيّنه لك الأول':
      'This lead is not assigned to you — ask an admin to assign it first',
    'الليد ده مش متعيّن ليك': 'This lead is not assigned to you',
    'الليد ده مش متوزّع عليك': 'This lead is not distributed to you',
    'مش مسموح — الليد ده مش مسند ليك': 'Not allowed — this lead is not assigned to you',
    'التيلي سيلز مايقفلش صفقات — حوّل الليد لمندوب مبيعات':
      'Telesales cannot close deals — transfer the lead to a sales agent',
    'إعادة تعيين الليد للأدمن أو المانيجر — استخدم طلب التحويل':
      'Reassigning a lead is for admins and managers — use a transfer request',
    'تعذّر إنشاء الليد': 'Could not create the lead',
    'رقم التليفون مطلوب': 'Phone number is required',
    'اختار ليد واحد على الأقل': 'Select at least one lead',
    'اختر ليد واحد على الأقل': 'Select at least one lead',
    'أقصى عدد 100 ليد في المرة الواحدة': 'Maximum 100 leads at a time',
    'مفيش ليدز في النطاق ده': 'No leads in that range',
    'مفيش ليدز مخصّصة للإرجاع': 'No assigned leads to return',
    'تقدر تحوّل ليدزك إنت بس': 'You can only transfer your own leads',
    'حدد بداية ونهاية النطاق بأرقام صحيحة': 'Set the range start and end as whole numbers',
    'تعذّر حساب أحمال المندوبين — حاول تاني': 'Could not calculate agent workloads — try again',
    'تعذر حساب التقييم لليد المحدد': 'Could not score the selected lead',
    'يرجى رفع ملف Excel (.xlsx)': 'Please upload an Excel file (.xlsx)',
    'الرابط مطلوب للبدء بالاستيراد': 'A link is required to start the import',
    'اختر الموظف المستلم': 'Choose the receiving agent',
    'الموظف المستلم غير موجود': 'The receiving agent was not found',
    'المكالمة ماتسجّلتش — جرّب تاني': 'The call was not logged — try again',
    'المدة لازم تكون من يوم لـ 60 يوم': 'The period must be between 1 and 60 days',
    'تقرير مش معروف': 'Unknown report',
    'غير مصرح لك بتشغيل هذا الفحص': 'You are not allowed to run this check',

    /* ─── الحسابات والصلاحيات ─── */
    'الموظف غير موجود': 'Employee not found',
    'الإيميل والباسورد والاسم مطلوبين': 'Email, password and name are required',
    'الإيميل مسجّل في نظام الدخول — جرّب إيميل مختلف':
      'That email is already registered — try a different one',
    'الباسورد لازم يكون 6 أحرف على الأقل': 'The password must be at least 6 characters',
    'الباسورد لازم 8 حروف على الأقل': 'The password must be at least 8 characters',
    'كلمة السر لازم تكون 8 أحرف على الأقل': 'The password must be at least 8 characters',
    'الاسم لازم يكون بين 2 و 80 حرف': 'The name must be between 2 and 80 characters',
    'دور غير صالح': 'Invalid role',
    'مش ممكن تحذف نفسك': 'You cannot delete yourself',
    'تاريخ التعيين لازم يكون بصيغة YYYY-MM-DD': 'The hire date must be in YYYY-MM-DD format',
    'البروفايل ده مش متاح ليك': 'This profile is not available to you',
    'غير مصرّح — الملف الشخصي متاح لصاحبه وللأدمن فقط':
      'Not authorised — a profile is visible to its owner and admins only',
    'غير مصرّح لك بتعديل الملف ده': 'You are not allowed to edit this profile',
    'صيغة الصورة غير صحيحة': 'Invalid image format',
    'الصورة كبيرة — اختر صورة أصغر': 'That image is too large — pick a smaller one',

    /* ─── المستندات ─── */
    'المستند مش موجود': 'Document not found',
    'غير مصرّح برفع مستندات شخصية لغيرك':
      'You are not allowed to upload personal documents for someone else',
    'الأونر بس يقدر يوافق على طلبات تنزيل المستندات':
      'Only the owner can approve document download requests',
    'الأونر بس يقدر يرفض طلبات تنزيل المستندات':
      'Only the owner can reject document download requests',
    'انتهت صلاحية الرابط — افتح المستند من النظام':
      'The link has expired — open the document from the system',

    /* ─── العقارات والمطوّرين ─── */
    'العقار غير موجود': 'Property not found',
    'مينفعش تمسح العقار ده — مرتبط بـ': 'This property cannot be deleted — it is linked to',
    'فشل حفظ العقار في قاعدة البيانات': 'Failed to save the property to the database',
    'المطوّر مش موجود': 'Developer not found',

    /* ─── المتجر والعربيات ─── */
    'العربية غير موجودة': 'Car not found',
    'لازم تشتري العربية الأول': 'You need to buy the car first',
    'تعذّر حساب رصيدك — حاول تاني': 'Could not calculate your balance — try again',
    'تعذّر حساب رصيدك دلوقتي — حاول تاني': 'Could not calculate your balance right now — try again',

    /* ─── الشراكات ─── */
    'مينفعش تشارك نفسك 🙂': 'You cannot partner with yourself 🙂',
    'نسب التقسيم لازم أرقام': 'The split percentages must be numbers',
    'مجموع نسب التقسيم لازم يكون 100%': 'The split percentages must add up to 100%',
    'عندك شراكة نشطة بالفعل — افسخها الأول':
      'You already have an active partnership — end it first',
    'الزميل ده عنده شراكة نشطة بالفعل': 'That colleague already has an active partnership',
    'الشراكة مش موجودة': 'Partnership not found',
    'الشراكة منتهية بالفعل': 'The partnership has already ended',
    'إنت مش طرف في الشراكة دي': 'You are not part of this partnership',
    'الدعوة دي مش ليك': 'This invitation is not for you',
    'الدعوة مش معلّقة': 'The invitation is not pending',
    'مفيش شراكة': 'No partnership',
    'الطلب مش موجود': 'Request not found',
    'النسبة لازم تكون رقم': 'The percentage must be a number',
    'التارجت مايكونش بالسالب': 'The target cannot be negative',

    /* ─── الحضور والـGPS ─── */
    '📍 لازم تفعّل الموقع (GPS) عشان تسجّل حضور — التسجيل من المكتب بس':
      '📍 Turn on location (GPS) to check in — check-in works from the office only',
    '📍 إشارة الموقع ضعيفة — اطلع لمكان مكشوف وحاول تاني':
      '📍 Weak location signal — move to an open area and try again',
    '⚙️ إحداثيات المكتب مش متظبطة — كلّم الأدمن':
      '⚙️ The office coordinates are not configured — contact the admin',
    'إحداثيات ناقصة': 'Missing coordinates',
    'أنت سجلت حضور النهاردة بالفعل': 'You have already checked in today',
    'أنت سجلت انصراف النهاردة بالفعل': 'You have already checked out today',
    'لازم تسجل حضور الأول': 'You need to check in first',
    'جدول الحضور لسه ما اتعمل — شغّل schema_complete.sql في Supabase':
      'The attendance table does not exist yet — run schema_complete.sql in Supabase',

    /* ─── الشات والرسايل ─── */
    'محتاجين المستلم': 'A recipient is required',
    'محتاجين المستلم ونص الرسالة': 'A recipient and a message are required',
    'محتاجين المستلم وملف صوت': 'A recipient and a voice file are required',
    'محتاجين المستلم وملف': 'A recipient and a file are required',
    'المستلم مش موجود': 'Recipient not found',
    'الرسالة مش موجودة': 'Message not found',
    'تقدر تمسح رسايلك انت بس': 'You can only delete your own messages',

    /* ─── التكاملات والتشغيل ─── */
    'Webhook غير موجود': 'Webhook not found',
    'الحملة غير موجودة': 'Campaign not found',
    'الفاتورة غير موجودة': 'Invoice not found',
    'client_name مطلوب': 'client_name is required',
    'status غير صالح': 'Invalid status',
    'to و subject مطلوبين': 'to and subject are required',
    'summary و start و end مطلوبين': 'summary, start and end are required',
    'الإيميل غير مفعّل — ظبّط إعدادات SMTP': 'Email is not enabled — configure the SMTP settings',
    'التقويم غير مفعّل — ظبّط GOOGLE_CALENDAR_TOKEN':
      'Calendar is not enabled — set GOOGLE_CALENDAR_TOKEN',
    'CRON_SECRET غير مضبوط': 'CRON_SECRET is not set',
    'CRON_SECRET غير مضبوط — لازم تظبطه قبل تشغيل التنظيف':
      'CRON_SECRET is not set — configure it before running the cleanup',
    'منصة غير مدعومة': 'Unsupported platform',
    'device_token مطلوب للهواتف': 'device_token is required for mobile',
    'subscription مطلوب للويب': 'subscription is required for web',
    'خطأ في التحويل:': 'Transfer error:',
    'تعذّر جلب الرقم': 'Could not fetch the number',

    /* ─── التحقق بخطوتين (2FA) ─── */
    '🔐 التحقق بخطوتين': '🔐 Two-factor authentication',
    'فعّل التحقق بخطوتين': 'Enable two-factor',
    'إلغاء التفعيل': 'Turn it off',
    'مفعّل ✅': 'Enabled ✅',
    'مش مفعّل': 'Not enabled',
    'حسابك محمي بكود من تطبيق المصادقة': 'Your account is protected by a code from your authenticator app',
    'كود من تطبيق المصادقة مع كلمة السر — بيمنع دخول حد معاه الباسورد لوحده':
      'A code from your authenticator app on top of your password — it stops anyone who only has the password',
    '١. افتح تطبيق مصادقة (Google Authenticator أو Microsoft Authenticator) وامسح الكود:':
      '1. Open an authenticator app (Google Authenticator or Microsoft Authenticator) and scan the code:',
    '٢. اكتب الكود اللي ظهر في التطبيق:': '2. Enter the code shown in the app:',
    'مش عارف تمسح؟ اكتب السر يدوي:': "Can't scan? Enter the secret manually:",
    'الكود ٦ أرقام': 'The code is 6 digits',
    'الكود غلط أو انتهت صلاحيته — جرّب الكود الجديد':
      'Wrong or expired code — try the new one',
    '✅ التحقق بخطوتين اتفعّل': '✅ Two-factor is on',
    'اتلغى التحقق بخطوتين': 'Two-factor turned off',
    'التحقق بخطوتين مش متاح دلوقتي': 'Two-factor is not available right now',
    'متأكد إنك عايز تلغي التحقق بخطوتين؟ حسابك هيبقى محمي بكلمة السر بس.':
      'Turn off two-factor? Your account will be protected by a password alone.',
    'تعذّر تفعيل التحقق بخطوتين:': 'Could not enable two-factor:',
    'تعذّر الإلغاء:': 'Could not turn it off:',
    '⏳ بيجهّز...': '⏳ Preparing…',
    'اكتب الكود من تطبيق المصادقة': 'Enter the code from your authenticator app',
    'الكود غلط أو انتهت صلاحيته': 'Wrong or expired code',
    'كود التحقق': 'Verification code',
    'محتاج كود التحقق بخطوتين': 'Two-factor code required',
    'التحقق بخطوتين بيتفعّل من صفحة «حسابي» في المتصفح — التسجيل محتاج جلسة المستخدم نفسه':
      'Two-factor is enabled from the My account page in the browser — enrolment needs your own session',

    /* ─── الدول (من مفتاح رقم العميل) ─── */
    'الإمارات 🇦🇪': 'UAE 🇦🇪',
    'السعودية 🇸🇦': 'Saudi Arabia 🇸🇦',
    'قطر 🇶🇦': 'Qatar 🇶🇦',
    'البحرين 🇧🇭': 'Bahrain 🇧🇭',
    'عُمان 🇴🇲': 'Oman 🇴🇲',
    'الكويت 🇰🇼': 'Kuwait 🇰🇼',
    'الأردن 🇯🇴': 'Jordan 🇯🇴',
    'لبنان 🇱🇧': 'Lebanon 🇱🇧',
    'سوريا 🇸🇾': 'Syria 🇸🇾',
    'العراق 🇮🇶': 'Iraq 🇮🇶',
    'اليمن 🇾🇪': 'Yemen 🇾🇪',
    'فلسطين 🇵🇸': 'Palestine 🇵🇸',
    'المغرب 🇲🇦': 'Morocco 🇲🇦',
    'الجزائر 🇩🇿': 'Algeria 🇩🇿',
    'تونس 🇹🇳': 'Tunisia 🇹🇳',
    'ليبيا 🇱🇾': 'Libya 🇱🇾',
    'السودان 🇸🇩': 'Sudan 🇸🇩',
    'نيجيريا 🇳🇬': 'Nigeria 🇳🇬',
    'كينيا 🇰🇪': 'Kenya 🇰🇪',
    'جنوب أفريقيا 🇿🇦': 'South Africa 🇿🇦',
    'مصر 🇪🇬': 'Egypt 🇪🇬',
    'تركيا 🇹🇷': 'Turkey 🇹🇷',
    'إيران 🇮🇷': 'Iran 🇮🇷',
    'باكستان 🇵🇰': 'Pakistan 🇵🇰',
    'الهند 🇮🇳': 'India 🇮🇳',
    'بنجلاديش 🇧🇩': 'Bangladesh 🇧🇩',
    'سريلانكا 🇱🇰': 'Sri Lanka 🇱🇰',
    'الفلبين 🇵🇭': 'Philippines 🇵🇭',
    'إندونيسيا 🇮🇩': 'Indonesia 🇮🇩',
    'ماليزيا 🇲🇾': 'Malaysia 🇲🇾',
    'الصين 🇨🇳': 'China 🇨🇳',
    'اليابان 🇯🇵': 'Japan 🇯🇵',
    'كوريا الجنوبية 🇰🇷': 'South Korea 🇰🇷',
    'روسيا 🇷🇺': 'Russia 🇷🇺',
    'بريطانيا 🇬🇧': 'United Kingdom 🇬🇧',
    'ألمانيا 🇩🇪': 'Germany 🇩🇪',
    'فرنسا 🇫🇷': 'France 🇫🇷',
    'إيطاليا 🇮🇹': 'Italy 🇮🇹',
    'إسبانيا 🇪🇸': 'Spain 🇪🇸',
    'هولندا 🇳🇱': 'Netherlands 🇳🇱',
    'سويسرا 🇨🇭': 'Switzerland 🇨🇭',
    'السويد 🇸🇪': 'Sweden 🇸🇪',
    'أستراليا 🇦🇺': 'Australia 🇦🇺',
    'نيوزيلندا 🇳🇿': 'New Zealand 🇳🇿',
    'البرازيل 🇧🇷': 'Brazil 🇧🇷',
    'أمريكا/كندا 🇺🇸': 'USA / Canada 🇺🇸',
    '🔒 تحميل البيانات لمالك النظام وحده':
      '🔒 Downloading data is for the system owner only',
    '🔒 إضافة وتعديل وقفل الحسابات لمالك النظام وحده — كلّم حسين':
      '🔒 Adding, editing and locking accounts is for the system owner only — talk to Hussein',

    /* ─────────── modules/accounting.py ─────────── */
    'المبلغ مطلوب': 'An amount is required',
    'قيود عمولة البيع/الإيجار بتتسجّل تلقائيًا من الصفقة نفسها':
      'Sale and rent commission entries are posted automatically from the deal itself',
    'غير مصرّح لك بالوصول لهذه الصفقة': 'You are not allowed to access this deal',
    'لا توجد حقول للتحديث': 'No fields to update',
    'تقدر تعدّل صفقاتك انت بس': 'You can only edit your own deals',

    /* ─────────── modules/agent_chat.py ─────────── */
    'اكتب سؤالك': 'Type your question',
    'السؤال طويل — اختصره شوية': 'That question is too long — shorten it a little',
    'مفيش اقتراح محدّد': 'No specific suggestion',
    'الوضع لازم يكون active أو observe': 'The mode must be active or observe',

    /* ─────────── modules/gamification.py ─────────── */
    'عنوان المهمة مطلوب': 'A quest title is required',
    'المهمة غير موجودة': 'Quest not found',
    'اسم السكواد مطلوب': 'A squad name is required',
    'squad_id مطلوب': 'squad_id is required',
    'السكواد ممتلئ (حد أقصى 4)': 'The squad is full (max 4)',

    /* ─────────── modules/messaging.py ─────────── */
    'template مطلوب — لازم قالب معتمد من Meta':
      'A template is required — it must be a Meta-approved template',
    'اسم الحساب مطلوب': 'An account name is required',
    'account_id و subject_id مطلوبين': 'account_id and subject_id are required',
    'account_id و to و text مطلوبين': 'account_id, to and text are required',
    'to و body مطلوبين': 'to and body are required',
    'اكتب سبب واضح للحجز (10 حروف على الأقل)':
      'Give a clear reason for the hold (at least 10 characters)',
    'اكتب سبب التصدير (10 حروف على الأقل)':
      'Give a reason for the export (at least 10 characters)',
    'مفيش حجز نشط بالمعرّف ده': 'No active hold with that id',
    'المحادثة غير موجودة': 'Conversation not found',
    'enabled مطلوب (true أو false)': 'enabled is required (true or false)',
    'الرقم ده مربوط بموظف — البوت مايردش على رقم موظف.':
      'That number belongs to an employee — the bot does not reply to an employee number.',
    'الحساب غير موجود': 'Account not found',
    'employee_id مطلوب (أو null لرقم الشركة)':
      'employee_id is required (or null for the company number)',
    'الموظف ده مش نشط': 'That employee is not active',
    'الموظف ده مش موجود': 'That employee does not exist',
    'اسم ملف غير صالح': 'Invalid file name',
    'الملف مش متاح': 'The file is not available',
    'SMS غير مفعّل — ظبّط مفاتيح Twilio': 'SMS is not enabled — configure the Twilio keys',

    /* ─────────── modules/offers.py ─────────── */
    'العرض غير موجود': 'Offer not found',
    'طلبات كتير — استنى شوية': 'Too many requests — wait a moment',
    'رد غير صالح': 'Invalid response',
    'الاسم مطلوب': 'A name is required',
    'الملف فاضي — لازم يكون فيه صف عناوين + بيانات':
      'The file is empty — it needs a header row plus data',
    'الملف لازم يحتوي على عمود "الاسم" أو "name"':
      'The file must contain a column named “الاسم” or “name”',

    /* ─────────── core.py ─────────── */
    'قسم التسويق مقفول على حسابك': 'The marketing section is closed for your account',
    '⏸️ صائب في وضع المراقبة — التوزيع والسحب متوقّفين.':
      '⏸️ Saeb is in observe mode — distribution and pull-back are paused.',
    'انتهت صلاحية الجلسة — سجل دخول مرة تانية': 'Your session expired — sign in again',
    'حسابك مش مربوط بشركة': 'Your account is not linked to a company',
    'غير مصرّح لك بالوصول لهذه الصفحة': 'You are not allowed to open this page',
  });
})();
