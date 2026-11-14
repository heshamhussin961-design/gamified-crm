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
