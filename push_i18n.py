"""
ترجمة إشعارات الموبايل (AR→EN).

الواجهة بتترجم في المتصفح: بتقرا النص من الصفحة وتبدّله. الإشعار
عمره ما بيعدّي على المتصفح — بيروح من السيرفر لتليفون الموظف على
طول. فالموظف اللي شغّال إنجليزي كان بيلاقي الواجهة إنجليزي
والإشعارات عربي.

الترجمة هنا مركزها **مكان واحد** (`send_push_to_employee` في
core.py) مش الـ٢٥ موضع اللي بيبعتوا. السبب: نص الإشعار في تلت
المواضع مش مكتوب عندها أصلاً — جاي من `lead_watchdog` أو
`sales_targets` أو من صف في الداتابيز. لو الترجمة اتحطت عند
النداء، الحالات دي كانت هتفضل عربي وهي أكتر إشعارات بتوصل فعلاً.

نفس منطق محرّك الواجهة: قاموس للنص الكامل، وقواعد للنصوص اللي
جوّاها اسم أو رقم متغيّر (دي مستحيل تبقى مفتاح قاموس — «٣ ليد»
و«٧ ليد» مدخلين مختلفين).

⚠️ الرجوع الآمن هو **النص العربي زي ما هو**. إشعار بالعربي لموظف
إنجليزي أحسن من إشعار فاضي أو نص مقطوع.
"""
import re

# ─── النص الكامل ───
PUSH_DICT = {
    'نشاط موظف': 'Employee activity',
    '📋 دفعة ليدز جديدة': '📋 New lead batch',
    # الليدز
    '📋 ليد جديد': '📋 New lead',
    '↩️ اترجعت ليدز': '↩️ Leads returned',
    '🔥 ليد ساخن محتاج رد': '🔥 A hot lead needs a reply',
    '🐕 متابعة مطلوبة': '🐕 Follow-up needed',
    '⏰ عميل مستني رد': '⏰ A client is waiting for a reply',
    'فيه عميل اتحوّل لك من فترة ومردتش — رجّعناه للبوت مؤقتاً.':
        'A client was handed to you a while ago and got no reply — we moved them back to the bot for now.',
    'رسالة جديدة': 'New message',

    # التقارير والإدارة
    '📊 التقرير الأسبوعي جاهز': '📊 The weekly report is ready',
    '🎯 الحد اليومي': '🎯 Daily minimum',
    '🎯 تقرير الحدود': '🎯 Minimums report',
    '😴 مندوبين واقفين': '😴 Idle agents',
    '🔔 نشاط موظف': '🔔 Employee activity',
    '🔵 دخول للنظام': '🔵 Signed in',
    '🚨 النسخة الاحتياطية فشلت': '🚨 The backup failed',
    '📄 طلب تنزيل مستند': '📄 Document download request',

    # الحساب والمهام
    '🗂️ كمّل بياناتك': '🗂️ Complete your details',
    'محتاجين تاريخ ميلادك وجنسيتك وعنوانك وبيانات الطوارئ.':
        'We need your date of birth, nationality, address and emergency contact.',
    '🎯 مهام جديدة': '🎯 New quests',
    '🤝 دعوة شراكة': '🤝 Partnership invitation',
    '🎉 الشراكة نشطة': '🎉 Partnership active',
    'إشعار جديد': 'New notification',
}

# ─── النصوص اللي جوّاها قيمة ───
#
# الاسم والرقم بيفضلوا زي ما هم؛ القالب بس هو اللي بيتترجم.
PUSH_RULES = [
    (re.compile(r'^📋 ليد جديد اتعين ليك:\s*(.+)$'), r'📋 New lead assigned to you: \1'),
    (re.compile(r'^(\d+) ليد جاهز للتواصل$'), r'\1 leads ready to contact'),
    (re.compile(r'^(.+?): حوّل ليد لموظف$'), r'\1: transferred a lead to a colleague'),
    (re.compile(r'^(.+?): غيّر حالة ليد$'), r'\1: changed a lead status'),
    (re.compile(r'^(.+?): أضاف ملاحظة على ليد$'), r'\1: added a lead note'),
    (re.compile(r'^(.+?): أعاد تعيين ليد$'), r'\1: reassigned a lead'),
    # توزيع الليدز
    (re.compile(r'^اتعين ليك:\s*(.+)$'), r'Assigned to you: \1'),
    (re.compile(r'^اترجع منك\s*(\d+)\s*ليد \(إجمالي مرات الإرجاع:\s*(\d+)\)$'),
     r'\1 lead(s) taken back from you (returns so far: \2)'),

    # الشات والرسايل
    (re.compile(r'^💬 رسالة من\s*(.+)$'), r'💬 Message from \1'),
    (re.compile(r'^📩 رسالة من\s*(.+)$'), r'📩 Message from \1'),

    # الحضور على النظام
    (re.compile(r'^(.+?)\s*فتح النظام دلوقتي$'), r'\1 just opened the system'),
    (re.compile(r'^⚪\s*(.+?)\s*خرج$'), r'⚪ \1 signed out'),
    (re.compile(r'^⚪ انتهى نشاط (.+)$'), r'⚪ \1 is now inactive'),
    (re.compile(r'^قعد (.+?) دقيقة · (\d+) طلب · (\d+) فعل مسجّل$'),
     r'Active for \1 minutes · \2 requests · \3 recorded actions'),
    (re.compile(r'^قعد (.+?) دقيقة · (\d+) طلب · ⚠️ مسجّلش أي مكالمة ولا واتساب$'),
     r'Active for \1 minutes · \2 requests · No call or WhatsApp action recorded'),

    # الشراكات
    (re.compile(r'^(.+?)\s*عايز يشاركك في الليدز$'), r'\1 wants to share leads with you'),
    (re.compile(r'^(.+?)\s*قبل دعوة الشراكة$'), r'\1 accepted the partnership invitation'),

    # المستندات
    (re.compile(r'^(.+?)\s*محتاج موافقتك على تنزيل مستند$'),
     r'\1 needs your approval to download a document'),

    # حارس الليدز (lead_watchdog)
    (re.compile(r'تنبيه: العميل «(.+?)» \((.+?)\) بقاله\s*(\d+)\s*يوم بلا أي تواصل\.'),
     r'Alert: client “\1” (\2) has had no contact for \3 day(s).'),
    (re.compile(r'ده عميل مهتم — النافذة بتتقفل\.'),
     'This one is interested — the window is closing.'),
    (re.compile(r'تابع معاه أو رجّعه للبول\.'), 'Follow up or return them to the pool.'),
    (re.compile(r'^⏰ العميل «(.+?)» بعتلك رسالة ومحدش ردّ عليه\.\s*'
                r'الرد السريع هو الفرق بين صفقة وعميل ضايع\.$'),
     r'⏰ Client “\1” messaged you and nobody replied. '
     r'A fast reply is the difference between a deal and a lost client.'),
    (re.compile(r'^العميل «(.+?)» بعتلك ومحدش ردّ عليه\.$'),
     r'Client “\1” messaged you and nobody replied.'),

    # الحد اليومي (sales_targets)
    (re.compile(r'^⚠️ إمبارح ماوصلتش الحد \((\d+) حركة\)\.\s*'
                r'النهاردة لسه قدامك — ابدأ بالليدز اللي مستنية رد\.$'),
     r'⚠️ You missed yesterday’s minimum (\1 actions). '
     r'Today is still ahead of you — start with the leads waiting for a reply.'),
    (re.compile(r'^⏸️\s*(\d+)\s*يوم تحت الحد\. مش هتاخد ليدز جديدة لحد ما تشتغل '
                r'على اللي معاك\.$'),
     r'⏸️ \1 day(s) below the minimum. You will not get new leads until you '
     r'work the ones you have.'),
    (re.compile(r'^🔄\s*(\d+)\s*يوم تحت الحد\. الليدز الساكتة اللي معاك رجعت للبول '
                r'عشان حد تاني يشتغل عليها\.$'),
     r'🔄 \1 day(s) below the minimum. Your idle leads went back to the pool '
     r'for someone else to work.'),
    (re.compile(r'^(.+?):\s*(\d+)\s*يوم تحت الحد — اتوقف عن استلام ليدز جديدة\.$'),
     r'\1: \2 day(s) below the minimum — stopped from receiving new leads.'),
    (re.compile(r'^(.+?):\s*(\d+)\s*يوم تحت الحد — الليدز الساكتة اترجعت للبول\.$'),
     r'\1: \2 day(s) below the minimum — idle leads returned to the pool.'),
]

_AR = re.compile(r'[؀-ۿ]')


# Fixed copy distinguishes real events without exposing customer data on the
# lock screen. Do not turn this into a pass-through for arbitrary titles/body.
_MOBILE_PREVIEWS = {
    '📋 ليد جديد': ('اتعيّن لك ليد جديد. افتح الإشعار لعرضه.', 'A new lead was assigned to you. Open this notification to view it.'),
    '📋 دفعة ليدز جديدة': ('دفعة ليدز جديدة جاهزة عندك.', 'A new lead batch is ready for you.'),
    '↩️ اترجعت ليدز': ('اتغيّر توزيع بعض الليدز. التفاصيل داخل التطبيق.', 'Your lead allocation changed. View the details in the app.'),
    '🔥 ليد ساخن محتاج رد': ('فيه ليد ساخن محتاج متابعة.', 'A hot lead needs your attention.'),
    '🐕 متابعة مطلوبة': ('فيه متابعة مطلوبة لعميل عندك.', 'A client assigned to you needs a follow-up.'),
    '⏰ عميل مستني رد': ('فيه عميل مستني رد الفريق.', 'A client is waiting for the team to reply.'),
    '📊 التقرير الأسبوعي جاهز': ('تقرير الأسبوع جاهز للعرض.', 'Your weekly report is ready to view.'),
    '🎯 الحد اليومي': ('عندك تحديث بخصوص هدف الشغل اليومي.', 'There is an update about your daily work target.'),
    '🎯 تقرير الحدود': ('تقرير أهداف الفريق جاهز للعرض.', 'The team targets report is ready to view.'),
    '😴 مندوبين واقفين': ('فيه أعضاء بالفريق محتاجين متابعة.', 'Some team members need a follow-up.'),
    '📄 طلب تنزيل مستند': ('طلب تنزيل مستند محتاج مراجعتك.', 'A document download request needs your review.'),
    '🎯 مهام جديدة': ('اتضافت مهام جديدة ليك.', 'New tasks were added for you.'),
    'رسالة جديدة': ('وصلتك رسالة جديدة داخل التطبيق.', 'You have a new in-app message.'),
}

_MOBILE_STAFF_ACTIONS = {
    'حوّل ليد لموظف': ('تحويل ليد', 'Lead transferred', 'transferred a lead to a colleague'),
    'غيّر حالة ليد': ('تغيير حالة ليد', 'Lead status changed', 'changed a lead status'),
    'أضاف ملاحظة على ليد': ('ملاحظة جديدة على ليد', 'Lead note added', 'added a note to a lead'),
    'أعاد تعيين ليد': ('إعادة تعيين ليد', 'Lead reassigned', 'reassigned a lead'),
    'سجّل مكالمة': ('مكالمة مسجّلة', 'Call logged', 'logged a call'),
    'بعت واتساب': ('رسالة واتساب مسجّلة', 'WhatsApp message logged', 'logged a WhatsApp message'),
    'بعت رسالة': ('رسالة مسجّلة', 'Message logged', 'sent a message'),
    'حدّد متابعة لليد': ('متابعة جديدة', 'Follow-up scheduled', 'scheduled a lead follow-up'),
    'عدّل بيانات ليد': ('تعديل بيانات ليد', 'Lead details updated', 'updated lead details'),
    'أضاف ليد جديد': ('إضافة ليد', 'Lead added', 'added a new lead'),
    'سجّل صفقة': ('صفقة مسجّلة', 'Deal recorded', 'recorded a deal'),
    'عدّل بيانات مالك': ('تعديل بيانات مالك', 'Owner details updated', 'updated property owner details'),
    'عدّل عقار': ('تعديل عقار', 'Property updated', 'updated a property'),
    'عدّل معاملة': ('تعديل معاملة', 'Transaction updated', 'updated a transaction'),
    'حدّث مهمة': ('تحديث مهمة', 'Task updated', 'updated a task'),
    'رفع مستند': ('رفع مستند', 'Document uploaded', 'uploaded a document'),
}


def mobile_preview(title, body, lang, *, staff_activity=False):
    """Return a useful, bounded preview; only staff-action templates name people."""
    english = lang == 'en'
    if staff_activity:
        actor, _, action = str(body).rpartition(': ')
        action_copy = _MOBILE_STAFF_ACTIONS.get(action)
        if actor and action_copy:
            ar_title, en_title, en_action = action_copy
            actor = ' '.join(actor.split())[:100]
            return (en_title, f'{actor}: {en_action}') if english else (ar_title, f'{actor}: {action}')
        return ('Employee activity', 'New staff activity. View the details in the app.') if english else (
            'نشاط موظف', 'اتسجّل نشاط جديد لموظف. التفاصيل داخل التطبيق.')
    copy = _MOBILE_PREVIEWS.get(title)
    if copy:
        return (PUSH_DICT[title], copy[1]) if english else (title, copy[0])
    return ('Al Saeb', 'Open Al Saeb to view your work update.') if english else (
        'Al Saeb', 'افتح تطبيق الصائب لعرض تفاصيل تحديث الشغل')


def inbox_english(value, fallback):
    """Use known templates; never present untranslated system prose as English."""
    if not value:
        return ''
    translated = translate_push(str(value), 'en')
    return fallback if translated == value and _AR.search(translated) else translated


def translate_push(text, lang):
    """يترجم نص إشعار للإنجليزي لو ده اللي الموظف مختاره."""
    if lang != 'en' or not text:
        return text
    key = ' '.join(str(text).split())
    hit = PUSH_DICT.get(key)
    if hit:
        return hit
    out, matched = key, False
    for pattern, repl in PUSH_RULES:
        if pattern.search(out):
            out = pattern.sub(repl, out)
            matched = True
    # ⚠️ العربي الفاضل بعد قاعدة اتطابقت **بيانات مش ترجمة ناقصة**
    # — اسم عميل أو موظف بالعربي جوّه القالب، ودي مالهاش ترجمة.
    # اللي مايطابقش أي قاعدة بيرجع عربي زي ما هو: نص المستخدم نفسه
    # (زي معاينة رسالة شات) مايتلمسش.
    return out if matched else text
