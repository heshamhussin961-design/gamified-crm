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
  });
})();
