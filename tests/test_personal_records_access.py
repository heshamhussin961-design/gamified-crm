"""
مين يشوف ومين يكتب في الملف الشخصي للموظف.

الجدول ده فيه **مرتبات وحسابات بنكية وأرقام جوازات**. أي توسيع في
الصلاحيات هنا لازم يبقى عليه إثبات، مش قراءة كود.
"""

import app
from tests._server_src import server_fn  # noqa: E402


# ═══════════════════════════════════════════════════════════════
#  الموظف بيعبّي بياناته — من غير الفلوس
# ═══════════════════════════════════════════════════════════════

def test_employee_cannot_edit_his_own_salary_or_iban():
    """
    ⚠️ أهم اختبار في الملف.

    الموظف بقى يعدّل ملفه (قبل كده كان الأدمن بس — عشان كده كان
    فيه صف واحد متعبّي في الجدول كله). بس `basic_salary` و
    `commission_pct` بنود تعاقد الشركة بتحدّدها، مش بيانات شخصية.

    والـIBAN أخطرهم: تغيير رقم الحساب هو الطريق الكلاسيكي لتحويل
    مرتب لحساب تاني، ولازم يبقى بقرار إداري متسجّل.
    """
    banned = {'basic_salary', 'allowances', 'commission_pct',
              'bank_name', 'iban', 'account_holder',
              'monthly_income', 'credit_note',
              'hire_date', 'contract_type', 'contract_expiry'}
    leaked = banned & app._PR_SELF_FIELDS
    assert not leaked, f'الموظف يقدر يعدّل حقول إدارية: {leaked}'


def test_employee_can_edit_his_actual_personal_data():
    """اللي حسين طلبه بالنص: تاريخ ميلاده وكل تفاصيله الشخصية."""
    must = {'date_of_birth', 'nationality', 'gender', 'marital_status',
            'address', 'personal_email',
            'emergency_name', 'emergency_phone', 'emergency_relation',
            'passport_no', 'emirates_id_no', 'visa_no'}
    missing = must - app._PR_SELF_FIELDS
    assert not missing, f'حقول شخصية مقفولة على صاحبها: {missing}'


def test_self_fields_are_all_real_columns():
    """
    لو اسم حقل اتغيّر في `_PR_FIELDS` وفضل هنا بالاسم القديم،
    الموظف هيحفظ وهو فاكر إنه اتحفظ — والخانة تفضل فاضية.
    """
    stray = app._PR_SELF_FIELDS - app._PR_FIELDS
    assert not stray, f'حقول مش موجودة في الجدول: {stray}'


def test_required_fields_are_all_self_editable():
    """
    اللافتة بتقول «كمّل بياناتك». لو حقل مطلوب مش من حقوقه، هيفضل
    يشوف اللافتة ومش قادر يقفلها — أسوأ من عدم وجودها.
    """
    stuck = set(app._PR_REQUIRED) - app._PR_SELF_FIELDS
    assert not stuck, f'مطلوب منه يملاها ومش قادر: {stuck}'


# ═══════════════════════════════════════════════════════════════
#  المدير
# ═══════════════════════════════════════════════════════════════

def test_manager_sees_the_file_but_not_the_sensitive_parts():
    """
    حسين طلب إن التفاصيل تظهر للأدمن والمدير. بس المدير زميل مش
    موارد بشرية — مايشوفش مرتبات زمايله ولا حساباتهم البنكية.
    """
    import inspect
    src = server_fn('_pr_can_access')
    assert "'manager'" in src, 'المدير مش متعامل معاه خالص'
    assert 'True, False, False' in src, (
        'المدير مفروض يشوف من غير الحسّاس ومن غير تعديل')


def test_stripping_actually_removes_money_fields():
    """`_pr_strip` هي اللي بتنفّذ — لو اتكسرت، المدير يشوف كل حاجة."""
    rec = {'date_of_birth': '1990-01-01', 'basic_salary': 25000,
           'iban': 'AE07', 'nationality': 'مصري', 'passport_no': 'A1'}
    out = app._pr_strip(dict(rec), see_sensitive=False)
    assert 'basic_salary' not in out
    assert 'iban' not in out
    assert 'passport_no' not in out
    assert out['nationality'] == 'مصري', 'شال حقول مش حسّاسة'
    # الأدمن بيشوف كل حاجة
    assert app._pr_strip(dict(rec), see_sensitive=True) == rec


def test_write_is_no_longer_admin_only_but_still_gated():
    """
    المسار اتفتح من `@check_role(['admin'])` لـ`@require_auth`.
    الحماية بقت جوّه الدالة — لازم تبقى موجودة فعلاً.
    """
    import inspect
    src = server_fn('upsert_personal_record')
    assert '_pr_editable_fields' in src, 'المسار اتفتح من غير أي فحص!'
    assert '403' in src, 'مفيش رفض للي مش مصرّح له'


def test_team_list_never_leaks_sensitive_fields():
    """
    ⚠️ شاشة الفريق بقت بتعرض «مين عبّى بياناته» — والرد بيروح لكل
    مدير.

    السؤال هو «عبّى ولا لأ» مش «إيه اللي كتبه». لو الاستعلام سحب
    الملف كله، المرتبات والحسابات البنكية وأرقام الجوازات بتبقى
    في رد بيتبعت لكل مدير — تسريب مستني يحصل.
    """
    import inspect

    import app
    src = server_fn('list_staff_targets')
    assert '_PR_REQUIRED' in src, 'مش بيحدّد الحقول — يبقى بيسحب الكل'
    for bad in ('basic_salary', 'iban', 'passport_no', 'commission_pct'):
        assert bad not in src, f'حقل حسّاس بيتسحب في قايمة الفريق: {bad}'
    assert "select('*')" not in src, 'select(*) على الملف الشخصي'


def test_missing_profile_row_counts_as_incomplete():
    """
    اللي مالوش صف أصلاً = مابدأش، مش «مكتمل». لو اتعرض كأنه تمام،
    الشاشة تقول إن الكل مكمّل والحقيقة إن محدش فتح الصفحة.
    """
    import inspect

    import app
    src = server_fn('list_staff_targets')
    assert "'complete': False" in src, (
        'الموظف اللي مالوش صف مش بيتحسب ناقص')
