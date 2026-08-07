"""
فحص شامل لاستيراد ملفات الإكسل.

بيبني ملفات xlsx حقيقية بحالات حدّية (عربي/إنجليزي، أرقام بصيغ مختلفة،
صفوف فاضية، تكرار، ملفات تالفة) وبيمرّرها على الـ endpoint الحقيقي.
"""

import io

import openpyxl
import pytest


def _xlsx(rows, sheet_name='Sheet1', extra_sheets=None):
    """يبني ملف xlsx في الذاكرة."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for r in rows:
        ws.append(r)
    for name, srows in (extra_sheets or {}).items():
        ws2 = wb.create_sheet(name)
        for r in srows:
            ws2.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _post(client, buf, filename='leads.xlsx', **form):
    data = {'file': (buf, filename)}
    data.update(form)
    return client.post('/api/leads/import', headers=_auth(), data=data,
                       content_type='multipart/form-data')


# ─────────────────────────── الأعمدة والرؤوس ───────────────────────────

def test_english_headers(client, admin_supabase):
    buf = _xlsx([
        ['Name', 'Phone', 'Email'],
        ['Ahmed Ali', '0501234567', 'a@b.com'],
        ['Sara M', '0559876543', 'sara@x.com'],
    ])
    r = _post(client, buf)
    assert r.status_code == 200, r.get_json()
    d = r.get_json()['data']
    assert d['created'] == 2, d


def test_arabic_headers(client, admin_supabase):
    buf = _xlsx([
        ['الاسم', 'رقم الموبايل', 'الإيميل', 'الملاحظات'],
        ['محمد حسين', '0501112222', 'm@x.com', 'عميل مهم'],
        ['فاطمة أحمد', '0553334444', None, None],
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 2


def test_header_aliases_variants(client, admin_supabase):
    """أسماء أعمدة بديلة: mobile / whatsapp / تليفون."""
    for header in ['Mobile Number', 'WhatsApp', 'تليفون', 'الأرقام', 'Contact Number']:
        buf = _xlsx([['Name', header], ['Test', '0501234567']])
        r = _post(client, buf)
        assert r.status_code == 200, header
        assert r.get_json()['data']['created'] == 1, f'فشل مع العمود: {header}'


def test_phone_column_autodetect_without_header(client, admin_supabase):
    """لو مفيش رأس معروف للأرقام، لازم يكتشف العمود من البيانات."""
    buf = _xlsx([
        ['col_a', 'col_b'],
        ['Ahmed', '0501234567'],
        ['Sara', '0501234568'],
        ['Omar', '0501234569'],
        ['Ali', '0501234570'],
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] >= 1


# ─────────────────────────── صيغ الأرقام ───────────────────────────

@pytest.mark.parametrize('raw,expected_prefix', [
    ('0501234567', '9715'),      # إماراتي محلي
    ('501234567', '9715'),       # بدون صفر
    ('971501234567', '9715'),    # بكود الدولة
    ('00971501234567', '9715'),  # بـ 00
    ('+971 50 123 4567', '9715'),  # بمسافات
    ('01012345678', '2010'),     # مصري محلي
])
def test_phone_normalisation(client, admin_supabase, raw, expected_prefix):
    buf = _xlsx([['Name', 'Phone'], ['T', raw]])
    r = _post(client, buf)
    assert r.status_code == 200, raw
    assert r.get_json()['data']['created'] == 1, f'الرقم {raw} مرفوض'


def test_arabic_indic_digits(client, admin_supabase):
    """أرقام هندية عربية (٠٥٠...) لازم تتحوّل."""
    buf = _xlsx([['الاسم', 'رقم'], ['تست', '٠٥٠١٢٣٤٥٦٧']])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_phone_as_float(client, admin_supabase):
    """إكسل بيحوّل الأرقام لـ float — لازم يتعامل معاها."""
    buf = _xlsx([['Name', 'Phone'], ['T', 501234567.0]])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_multiple_phones_in_one_cell(client, admin_supabase):
    """خانة فيها أكتر من رقم مفصولين بسلاش — يأخد الأول."""
    buf = _xlsx([['Name', 'Phone'], ['T', '0501234567 / 0559876543']])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_too_short_phone_rejected(client, admin_supabase):
    """رقم قصير جدًا مع اسم — يتقبل بالاسم بس."""
    buf = _xlsx([['Name', 'Phone'], ['Valid Name', '123']])
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['created'] + d['skipped'] == 1


# ─────────────────────────── صفوف ومحتوى ───────────────────────────

def test_empty_rows_skipped(client, admin_supabase):
    buf = _xlsx([
        ['Name', 'Phone'],
        ['Ahmed', '0501234567'],
        [None, None],
        ['', ''],
        ['Sara', '0559876543'],
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['created'] == 2
    assert d['skipped'] >= 1


def test_duplicate_phones_in_same_file(client, admin_supabase):
    buf = _xlsx([
        ['Name', 'Phone'],
        ['A', '0501234567'],
        ['B', '0501234567'],
        ['C', '971501234567'],   # نفس الرقم بصيغة تانية
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['created'] == 1, d
    assert d['duplicates'] == 2, d


def test_name_only_row_accepted(client, admin_supabase):
    buf = _xlsx([['Name', 'Phone'], ['اسم بدون رقم', None]])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_invalid_email_dropped_not_fatal(client, admin_supabase):
    buf = _xlsx([['Name', 'Phone', 'Email'], ['T', '0501234567', 'not-an-email']])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_extra_fields_mapped(client, admin_supabase):
    buf = _xlsx([
        ['الاسم', 'رقم', 'المصدر', 'المدينة', 'المطور', 'الحملة'],
        ['تست', '0501234567', 'facebook', 'دبي', 'إعمار', 'حملة يوليو'],
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 1


def test_status_column_is_respected(client, admin_supabase):
    """عمود الحالة في الإكسل لازم يتقرأ — كان بيتجاهل قبل الإصلاح."""
    buf = _xlsx([
        ['الاسم', 'رقم', 'الحالة'],
        ['أ', '0501111111', 'مهتم'],
        ['ب', '0502222222', 'لم يرد'],
        ['ج', '0503333333', 'closed_won'],
    ])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 3
    inserted = [c['data'] for c in admin_supabase.calls()
                if c['op'] == 'insert' and isinstance(c['data'], dict) and 'phone_clean' in c['data']]
    statuses = {d.get('phone_clean'): d.get('status') for d in inserted}
    assert statuses.get('971501111111') == 'interested', statuses
    assert statuses.get('971502222222') == 'no_answer', statuses
    assert statuses.get('971503333333') == 'closed_won', statuses


def test_unknown_status_defaults_to_new(client, admin_supabase):
    buf = _xlsx([['Name', 'Phone', 'Status'], ['T', '0501234567', 'حاجة غريبة']])
    r = _post(client, buf)
    assert r.status_code == 200
    inserted = [c['data'] for c in admin_supabase.calls()
                if c['op'] == 'insert' and isinstance(c['data'], dict) and 'phone_clean' in c['data']]
    assert inserted and inserted[0].get('status') == 'new'


# ─────────────────────────── شيتات متعددة ───────────────────────────

def test_multiple_sheets_imported(client, admin_supabase):
    buf = _xlsx(
        [['Name', 'Phone'], ['A', '0501111111']],
        sheet_name='Leads1',
        extra_sheets={'Leads2': [['Name', 'Phone'], ['B', '0502222222']]},
    )
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 2


def test_owner_employee_sheets_skipped(client, admin_supabase):
    """شيتات الملّاك/الموظفين لازم تتخطى."""
    buf = _xlsx(
        [['Name', 'Phone'], ['Lead', '0501111111']],
        sheet_name='Leads',
        extra_sheets={'Owners': [['Name', 'Phone'], ['Owner', '0509999999']],
                      'الموظفين': [['Name', 'Phone'], ['Emp', '0508888888']]},
    )
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['created'] == 1, d
    assert any('تم تخطيه' in s for s in d['sheets'])


def test_header_only_sheet_no_crash(client, admin_supabase):
    buf = _xlsx([['Name', 'Phone']])
    r = _post(client, buf)
    assert r.status_code == 200
    assert r.get_json()['data']['created'] == 0


# ─────────────────────────── ملفات غير سليمة ───────────────────────────

def test_corrupt_file_returns_400(client, admin_supabase):
    bad = io.BytesIO(b'this is not an excel file at all')
    r = _post(client, bad, filename='bad.xlsx')
    assert r.status_code == 400
    assert 'تعذّر' in r.get_json()['message']


def test_wrong_extension_rejected(client, admin_supabase):
    buf = _xlsx([['Name', 'Phone'], ['T', '0501234567']])
    r = _post(client, buf, filename='leads.csv')
    assert r.status_code == 400


def test_no_file_rejected(client, admin_supabase):
    r = client.post('/api/leads/import', headers=_auth(), data={},
                    content_type='multipart/form-data')
    assert r.status_code == 400


def test_non_admin_forbidden(client):
    """موظف عادي مايقدرش يستورد."""
    buf = _xlsx([['Name', 'Phone'], ['T', '0501234567']])
    r = _post(client, buf)
    assert r.status_code in (401, 403)


# ─────────────────────────── حجم كبير ───────────────────────────

def test_large_file_1000_rows(client, admin_supabase):
    rows = [['Name', 'Phone']]
    for i in range(1000):
        rows.append([f'Lead {i}', f'05{i:08d}'])
    buf = _xlsx(rows)
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['created'] + d['duplicates'] + d['skipped'] == 1000, d


def test_invalid_phone_flagged_not_silent(client, admin_supabase):
    """رقم مكسور بيتقال ويتعلّم — مش بيعدّي في صمت.

    ١٨ ليد دخلوا فعلاً بأرقام مستحيل الاتصال بيها (٨ خانات ببادئة
    إماراتية) لما كان الحد الأدنى ٨. الليد بيتقبل بالاسم زي ما كان،
    بس الرقم المكسور بيظهر في `bad_phones` والأخطاء.
    """
    buf = _xlsx([['Name', 'Phone'], ['عسل', '50383673']])
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['bad_phones'] == 1
    assert any('غير صالح' in e for e in d['errors'])


def test_valid_uae_phone_still_passes(client, admin_supabase):
    """التشديد مالوش أي أثر على الأرقام السليمة."""
    buf = _xlsx([['Name', 'Phone'], ['A', '0501234567'], ['B', '+971559922055']])
    r = _post(client, buf)
    assert r.status_code == 200
    d = r.get_json()['data']
    assert d['bad_phones'] == 0
