"""
qual_flow.py — بوت تأهيل العملاء على واتساب (الـ٦ أسئلة).

**ليه نص مرقّم مش أزرار؟** الأزرار التفاعلية محتاجة WhatsApp Cloud
API برقم هاتف حقيقي (رقمنا لسه placeholder)، والإرسال الفعلي بيمشي
على بوابة الـQR اللي بتبعت نص عادي بس. فالأسئلة بتتبعت كقائمة
مرقّمة والعميل يرد برقم (١، ٢...) أو بالنص.

**منطق نقي:** الحالة (خطوة + إجابات) بتتخزّن برّه (جدول
`wa_qual_sessions`) وبتتمرّر للدوال — فالمحرّك يتّختبر من غير واتساب.

عند الاكتمال بيرجّع `lead` — الويبهوك ينشئ الليد ويوزّعه على العدلي.
"""

# كل سؤال: مفتاح (بيتخزّن في الليد)، نص، وخيارات (تسمية → قيمة تتخزّن)
QUESTIONS = [
    {
        'key': 'purpose',
        'title': '2️⃣ نوع الوحدة اللي بتدوّر عليها؟',   # يظهر بعد الترحيب
        'q': 'اختار اللي يناسبك:',
        'options': [
            ('🏠 عقار للسكن', 'residence'),
            ('📈 عقار للاستثمار', 'investment'),
            ('🏢 عقار تجاري', 'commercial'),
            ('🔄 بيع أو إعادة بيع عقار', 'resell'),
        ],
    },
    {
        'key': 'unit_type',
        'q': 'نوع الوحدة اللي بتدوّر عليها؟',
        'options': [
            ('🛏️ غرفة وصالة', '1br'),
            ('🛏️ غرفتين وصالة', '2br'),
            ('🛏️ 3 غرف وصالة', '3br'),
            ('🏡 تاون هاوس', 'townhouse'),
            ('🏡 فيلا', 'villa'),
            ('❓ أخرى', 'other'),
        ],
    },
    {
        'key': 'budget',
        'q': 'الميزانية التقريبية اللي تناسبك؟',
        'options': [
            ('1 – 2 مليون درهم', '1-2m'),
            ('2 – 3 مليون درهم', '2-3m'),
            ('3 – 5 مليون درهم', '3-5m'),
            ('5+ مليون درهم', '5m+'),
            ('أحتاج مساعدة في تحديد الميزانية', 'help'),
        ],
    },
    {
        'key': 'area',
        'q': 'أي منطقة تفضّل؟',
        'options': [
            ('📍 أبوظبي', 'abudhabi'),
            ('📍 دبي', 'dubai'),
            ('📍 منطقة أخرى', 'other_area'),
            ('📍 خارج الإمارات', 'outside_uae'),
            ('📍 لا توجد منطقة محددة', 'any'),
        ],
    },
    {
        'key': 'payment',
        'q': 'كيف تفضّل شراء العقار؟',
        'options': [
            ('💰 كاش', 'cash'),
            ('💳 تمويل بنكي', 'finance'),
            ('🔄 لم أحدد بعد', 'undecided'),
        ],
    },
    {
        'key': 'timeline',
        'q': 'متى تخطط للشراء؟',
        'options': [
            ('🔥 فورًا', 'now'),
            ('📅 خلال 3 أشهر', '3m'),
            ('📅 خلال 6 أشهر', '6m'),
            ('🔎 مجرد استكشاف حاليًا', 'exploring'),
        ],
    },
]

GREETING = (
    'أهلًا بك في مجموعة الصائب العقارية 👋\n\n'
    'بخبرة تفوق ١٢ عامًا، يسعدنا نكون معك في العثور على العقار الأنسب '
    'لاحتياجاتك.'
)

CLOSING = (
    'سيقوم أحد المستشارين المحترفين بالتواصل معكم خلال ٢٤ ساعة.\n\n'
    'شكرًا لانتظارك 🙏'
)


def _render(step):
    """نص السؤال رقم step كقائمة مرقّمة."""
    qd = QUESTIONS[step]
    lines = []
    if step == 0:
        lines.append(GREETING + '\n')
    lines.append(qd['q'])
    for i, (label, _) in enumerate(qd['options'], 1):
        lines.append(f'{i}️⃣ {label}' if i <= 9 else f'{i}. {label}')
    lines.append('\n(اكتب رقم الاختيار)')
    return '\n'.join(lines)


def _match(step, text):
    """يحوّل رد العميل (رقم أو نص) لقيمة الخيار. None لو مش مفهوم."""
    qd = QUESTIONS[step]
    t = (text or '').strip()
    # رقم لاتيني أو هندي
    digits = t.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789'))
    for token in digits.replace('️⃣', ' ').split():
        if token.isdigit():
            n = int(token)
            if 1 <= n <= len(qd['options']):
                return qd['options'][n - 1][1]
            break
    # مطابقة نصية (لو كتب جزء من التسمية)
    low = t.lower()
    for label, value in qd['options']:
        clean = ''.join(c for c in label if c.isalnum() or c == ' ').strip().lower()
        if clean and clean in low:
            return value
    return None


def start():
    """حالة جديدة + أول رسالة."""
    return {'step': 0, 'answers': {}}, _render(0)


def advance(state, text):
    """
    يعالج رد العميل ويرجّع (state_جديدة, reply, lead|None).

    - lead != None → الأسئلة خلصت؛ الويبهوك ينشئ الليد بيه.
    - reply = رسالة ترجع للعميل (سؤال تاني، أو إعادة السؤال، أو الختام).
    """
    step = state.get('step', 0)
    answers = dict(state.get('answers', {}))
    value = _match(step, text)
    if value is None:
        # مش فاهم — نعيد نفس السؤال بلطف
        return state, 'مفهمتش اختيارك 🙏 اكتب رقم من القائمة:\n\n' + _render(step), None
    answers[QUESTIONS[step]['key']] = value
    nxt = step + 1
    if nxt < len(QUESTIONS):
        return {'step': nxt, 'answers': answers}, _render(nxt), None
    # خلصت — نبني بيانات الليد
    lead = _to_lead(answers)
    return {'step': nxt, 'answers': answers, 'done': True}, CLOSING, lead


def _to_lead(answers):
    """يحوّل الإجابات لحقول ليد + ملخّص نصّي."""
    labels = {}
    for qd in QUESTIONS:
        opts = dict((v, l) for l, v in qd['options'])
        val = answers.get(qd['key'])
        labels[qd['key']] = opts.get(val, val)
    summary = ' • '.join(
        f'{name}: {labels.get(key)}'
        for key, name in [('purpose', 'الغرض'), ('unit_type', 'الوحدة'),
                          ('budget', 'الميزانية'), ('area', 'المنطقة'),
                          ('payment', 'الدفع'), ('timeline', 'التوقيت')]
        if labels.get(key))
    # أعمدة موجودة في leads بس. الملخّص الكامل (فيه الميزانية والدفع
    # والتوقيت) بيتحط كملاحظة على الليد — `_summary` بيتشال قبل الإدراج.
    return {
        'source': 'whatsapp_qualform',
        'status': 'new',
        'quality': 'warm',
        'property_type': labels.get('unit_type'),
        'preferred_location': labels.get('area'),
        '_summary': summary,
    }
