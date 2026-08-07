"""
منع تكرار الليدز.

**الأرقام اللي الشغل ده اتبنى عليها (٧ أغسطس ٢٠٢٦):**
١٠,٤٧٩ ليد نشط — ١٠,٤٥١ رقم فريد — **٢٨ نسخة زيادة**، ومنهم واحدة
عند **مندوبين مختلفين**.

**السبب:** ١٠ مسارات مختلفة بتعمل `leads.insert`، تلاتة منهم بس
كانوا بيفحصوا الرقم. وأزواج المصادر في القاعدة بتقول القصة بوضوح:
`excel_import,manual` و`WhatsApp,manual` و`excel_import,whatsapp` —
يعني العميل موجود، وجه تاني من باب مختلف.

النسبة كانت ٠.٢٧٪ وبتكبر مع كل استيراد.
"""

import ast

import lead_upsert


class _Res:
    def __init__(self, data): self.data = data


class _Q:
    """قاعدة بيانات وهمية بتفتكر اللي اتكتب فيها — عشان الفحص يشوفه."""

    def __init__(self, store, table):
        self._s, self._t, self._eq = store, table, {}

    def select(self, *a, **k): return self
    def order(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def in_(self, col, vals):
        self._eq[col] = ('in', vals)
        return self

    def eq(self, col, val):
        self._eq[col] = ('eq', val)
        return self

    def insert(self, row):
        rows = row if isinstance(row, list) else [row]
        for r in rows:
            r = dict(r)
            r.setdefault('id', f'L{len(self._s[self._t]) + 1}')
            r.setdefault('created_at', '2026-01-01')
            r.setdefault('is_active', True)
            self._s[self._t].append(r)
        self._pending = _Res(self._s[self._t][-len(rows):])
        return self

    def update(self, data):
        self._upd = data
        return self

    def execute(self):
        if hasattr(self, '_pending'):
            out, self._pending = self._pending, None
            return out
        rows = self._s[self._t]
        for col, (op, val) in self._eq.items():
            rows = [r for r in rows
                    if (r.get(col) in val if op == 'in' else r.get(col) == val)]
        if hasattr(self, '_upd'):
            for r in rows:
                r.update(self._upd)
            self._upd = None
        return _Res(list(rows))


class _DB:
    def __init__(self): self.store = {'leads': [], 'employees': []}
    def table(self, t): return _Q(self.store, t)


# ═══════════════════════════════════════════════════════════════
#  السلوك
# ═══════════════════════════════════════════════════════════════

def test_same_number_does_not_become_two_leads():
    db = _DB()
    a, new_a = lead_upsert.upsert_lead(db, {'phone': '+971 50 123 4567', 'name': 'أحمد'})
    b, new_b = lead_upsert.upsert_lead(db, {'phone': '971501234567', 'name': 'أحمد م'})
    assert new_a is True and new_b is False
    assert len(db.store['leads']) == 1
    assert a['id'] == b['id']


def test_phone_shapes_are_the_same_key():
    """
    ⚠️ الحالات دي **مأخوذة من قاعدة البيانات الحقيقية** (٧ أغسطس
    ٢٠٢٦). `clean_phone` كانت `re.sub(r'\\D','',…)` وبس — والـdocstring
    كانت بتدّعي إنها بتوحّد الصيغ وهي مابتعملش.

    النتيجة: ١٦ عميل اتخزّنوا بصيغتين، والفهرس الفريد مشافهمش
    مكررين لأن المفتاح مختلف حرفياً — يعني الحارس كان موجود
    وبيحرس الحاجة الغلط.
    """
    cases = {
        # كود الدولة + الصفر المحلي (٩ حالات في القاعدة)
        '9710501233628': '971501233628',
        '9710554945555': '971554945555',
        '9710568994370': '971568994370',
        # كود الدولة مكرر (٣ حالات)
        '971971506115013': '971506115013',
        '971971507897879': '971507897879',
        # كود إماراتي ملزوق فوق رقم سوري كامل
        '971963997155888': '963997155888',
        # الصيغ العادية
        '00971501234567': '971501234567',
        '0501234567':     '971501234567',
        '+971 50 123 4567': '971501234567',
        '971-50-123-4567': '971501234567',
    }
    for raw, expected in cases.items():
        assert lead_upsert.clean_phone(raw) == expected, \
            f'{raw} → {lead_upsert.clean_phone(raw)} (المفروض {expected})'


def test_typos_are_never_auto_corrected():
    """
    ⚠️ أربعة من الـ١٦ مش مشكلة صيغة — دي غلطات كتابة:
        291030331032 مقابل 201030331032   (٢٩ بدل ٢٠)
        991585701017 مقابل 971585701017   (٩٩ بدل ٩٧)
        91603860550  مقابل 919603860550   (رقم ناقص)

    تصحيحها **تخمين**. لو خمّنّا غلط، رسالة واتساب أو مكالمة بتروح
    لشخص تاني خالص — وده ضرر أكبر من نسخة مكررة. دي بتتساب
    للمراجعة اليدوية.
    """
    for typo in ('291030331032', '991585701017', '91603860550',
                 '919603860550', '963997155888'):
        assert lead_upsert.clean_phone(typo) == typo, \
            f'اتصلّح لوحده: {typo} → {lead_upsert.clean_phone(typo)}'


def test_a_short_number_never_loses_its_country_code():
    """
    ⚠️ حارس على منطق قص الكود نفسه: لو الشرط اتوسّع، رقم إماراتي
    عادي `971501234567` ممكن يتقصّ ويبقى `501234567` — وساعتها كل
    الأرقام تبقى مفاتيح جديدة والداتا كلها تتلغبط.
    """
    for good in ('971501234567', '971559006834', '201030331032'):
        assert lead_upsert.clean_phone(good) == good


def test_the_merge_groups_by_the_normalised_key():
    """
    التوحيد في `clean_phone` لوحده مابيصلّحش اللي اتخزّن غلط قبله.
    سكريبت الدمج لازم يجمّع على المفتاح **بعد** التوحيد، وإلا
    الـ١٦ يفضلوا زي ما هم.
    """
    src = open('scripts/merge_duplicate_leads.py', encoding='utf-8').read()
    i = src.index('def _groups')
    body = src[i:i + 800]
    assert 'clean_phone(' in body, 'الدمج لسه بيجمّع على الرقم الخام'


def test_the_agents_lead_is_never_stolen():
    """
    ⚠️ أخطر حالة. لو استيراد بيكتب `assigned_to` فوق الموجود، المندوب
    اللي شغّال على العميل ده من أسبوع بيلاقيه اختفى من عنده.

    نسخة مكررة مشكلة؛ ليد بيتسحب من مندوب من ورا ظهره مشكلة أكبر.
    """
    db = _DB()
    lead_upsert.upsert_lead(db, {'phone': '971500000001', 'assigned_to': 'EMP-A'})
    lead, created = lead_upsert.upsert_lead(db, {'phone': '971500000001',
                                                 'assigned_to': 'EMP-B'})
    assert created is False
    assert db.store['leads'][0]['assigned_to'] == 'EMP-A'
    assert 'assigned_to' in lead_upsert.PROTECTED


def test_a_real_name_is_not_replaced_by_a_placeholder():
    """
    الاسم اللي المندوب كتبه بإيده ماينفعش يتمسح بـ«عميل واتساب»
    جاي من ويبهوك. الخانات الفاضية بس هي اللي بتتملى.
    """
    db = _DB()
    lead_upsert.upsert_lead(db, {'phone': '971500000002', 'name': 'أحمد الشامي',
                                 'email': None})
    lead, _ = lead_upsert.upsert_lead(db, {'phone': '971500000002',
                                           'name': 'عميل واتساب',
                                           'email': 'a@b.com'})
    assert lead['name'] == 'أحمد الشامي', 'الاسم الحقيقي اتمسح'
    assert lead['email'] == 'a@b.com', 'الخانة الفاضية ماتملتش'


def test_notes_are_appended_not_overwritten():
    """ملاحظة المندوب من مكالمة امبارح ماتضيعش عشان استيراد جديد."""
    db = _DB()
    lead_upsert.upsert_lead(db, {'phone': '971500000003', 'notes': 'اتكلمت معاه الاتنين'})
    lead, _ = lead_upsert.upsert_lead(db, {'phone': '971500000003', 'notes': 'مهتم بالمارينا'})
    assert 'اتكلمت معاه الاتنين' in lead['notes']
    assert 'مهتم بالمارينا' in lead['notes']


def test_a_lead_without_a_phone_is_still_added():
    """ليد من غير رقم مالوش هوية — مايتمنعش، بس مايتفحصش."""
    db = _DB()
    _, c1 = lead_upsert.upsert_lead(db, {'name': 'واحد', 'email': 'x@y.com'})
    _, c2 = lead_upsert.upsert_lead(db, {'name': 'تاني', 'email': 'z@y.com'})
    assert c1 and c2
    assert len(db.store['leads']) == 2


def test_a_failed_check_is_loud_not_silent(caplog):
    """
    ⚠️ فحص فشل ≠ رقم مش موجود. لو الاستعلام وقع وسكتنا، النسخة
    المكررة بتتعمل من غير ما حد يعرف ليه — وده بالظبط اللي كان
    بيحصل في مسار الإكسل (كان بيسجّل على `debug` ويكمّل).
    """
    class _Boom(_DB):
        def table(self, t):
            raise RuntimeError('الاتصال قطع')

    import contextlib
    import logging
    with caplog.at_level(logging.ERROR), contextlib.suppress(Exception):
        lead_upsert.upsert_lead(_Boom(), {'phone': '971500000004'})
    # `getMessage()` بتركّب الرسالة مع الوسائط — `r.message` لوحدها
    # بتسيب `%s` من غير ما تتملى، والمقارنة عليها بتبقى هشّة.
    assert any('فحص التكرار فشل' in r.getMessage() for r in caplog.records), \
        'الفشل عدّى بالصمت'


# ═══════════════════════════════════════════════════════════════
#  كل المسارات لازم تعدّي من نفس الباب
# ═══════════════════════════════════════════════════════════════

WRITE_PATHS = ('app.py', 'modules/messaging.py', 'outreach.py')


def test_no_raw_insert_left_in_the_web_paths():
    """
    ⚠️ الفحص ده هو اللي بيمنع رجوع المشكلة. أي مسار جديد بيعمل
    `leads.insert` بإيده بيفتح الباب تاني — والباب فضل مفتوح شهور
    آخر مرة لأن محدش كان بيعدّ المسارات.

    المستثنى الوحيد: `lead_upsert.py` نفسه، وهو اللي بيعمل الإضافة
    الحقيقية بعد الفحص.
    """
    offenders = []
    for path in WRITE_PATHS:
        src = open(path, encoding='utf-8').read()
        for node in ast.walk(ast.parse(src)):
            if not isinstance(node, ast.Call):
                continue
            txt = ast.unparse(node)
            if "table('leads').insert" in txt:
                offenders.append(f'{path}: {txt[:70]}')
    assert not offenders, 'مسارات بتضيف ليد من غير فحص:\n' + '\n'.join(offenders)


def test_the_scripts_check_before_a_bulk_insert():
    """
    السكريبتات بتضيف بالآلاف، فبتستخدم فحص دفعة واحدة (`in_`) مش
    `upsert_lead` صف صف — استعلام لكل ٥٠ بدل ٥٠ استعلام. لازم يفضل
    فيه فحص.
    """
    for path in ('import_leads.py', 'distribute_leads.py'):
        src = open(path, encoding='utf-8').read()
        i = src.index("table('leads').insert")
        assert "in_(\n" in src[:i] or "in_(" in src[max(0, i - 1500):i], \
            f'{path}: بيضيف دفعة من غير فحص الموجود'


# ═══════════════════════════════════════════════════════════════
#  الحزام الأخير: قاعدة البيانات
# ═══════════════════════════════════════════════════════════════

def test_the_database_has_the_final_guard():
    """
    ⚠️ فحص بايثون بيعدّي في حالة واحدة: اتنين بيضيفوا نفس الرقم في
    نفس اللحظة. جونيكورن ٤ عمال × ٨ خيوط — الفحص بيقول «مش موجود»
    للاتنين.

    الحالة نادرة، بس بتحصل بالظبط لما مندوبين يشتغلوا على نفس
    القايمة — يعني في أكتر لحظة بتهمّ.
    """
    schema = open('schema_local.sql', encoding='utf-8').read()
    assert 'uq_leads_phone_active' in schema, 'مافيش قيد فريد في السكيما'
    i = schema.index('uq_leads_phone_active')
    assert 'UNIQUE' in schema[max(0, i - 100):i]


def test_the_unique_index_is_partial():
    """
    ⚠️ لو الفهرس مش جزئي، الليد المعطّل (المدموج أو المؤرشف) بيمنع
    رجوع رقمه — فعميل قديم بيرجع تاني بيفشل برسالة مالهاش معنى.
    """
    schema = open('schema_local.sql', encoding='utf-8').read()
    i = schema.index('uq_leads_phone_active')
    block = schema[i:i + 300]
    assert 'WHERE is_active' in block, 'الفهرس شامل — المعطّل هيمنع رجوع الرقم'


def test_the_migration_refuses_to_run_on_dirty_data():
    """
    الهجرة لازم تقف بصوت لو لسه فيه مكرر — مش تفشل برسالة بوستجرس
    غامضة عن انتهاك قيد.
    """
    m = open('migrations/2026_08_07_leads_phone_unique.sql', encoding='utf-8').read()
    assert 'RAISE EXCEPTION' in m
    assert 'merge_duplicate_leads.py' in m, 'الرسالة مش بتقول تعمل إيه'
    assert m.index('RAISE EXCEPTION') < m.index('CREATE UNIQUE INDEX')
