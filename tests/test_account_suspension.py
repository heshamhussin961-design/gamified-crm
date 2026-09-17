"""
إيقاف الحساب: `is_active` لازم يمنع الدخول زي `is_locked` بالظبط.

**العطل اللي الملف ده بيثبّته:**
جدول `employees` فيه عَلَمين للمنع — `is_locked` (قفل تأديبي مؤقّت)
و`is_active` (الحساب اتشال من الخدمة). التوثيق كان بيفحص الأول **بس**.

يعني موظف موقوف كان بيفضل داخل النظام وشايف كل حاجة. اتأكدنا على
الإنتاج: حساب `is_active = false` جاب `/api/leads` بـ`is_admin_view:
true` على كل الـ١٠,٤٩١ ليد.

الواجهة بتكتب `is_active = false` وقت الإيقاف، فاللي بيوقف موظف
بيفتكر إنه قفل الباب — والباب مفتوح لحد ما حد يفتكر العَلَم التاني.
"""

import core


def _emp(**over):
    row = {'id': 'test-user-id', 'is_locked': False, 'is_active': True}
    row.update(over)
    return row


def _check(fake_supabase, **over):
    """بيرجّع سبب المنع (أو None) لحساب بالحالة دي."""
    core._locked_cache.clear()
    fake_supabase.set_table_default('employees', _emp(**over))
    return core._is_user_locked('test-user-id')


def test_active_account_passes(client, fake_supabase):
    assert _check(fake_supabase) is None


def test_locked_account_is_blocked(client, fake_supabase):
    """القفل التأديبي — كان شغّال قبل الإصلاح ولازم يفضل."""
    reason = _check(fake_supabase, is_locked=True)
    assert reason and 'مقفول' in reason


def test_suspended_account_is_blocked(client, fake_supabase):
    """
    ⚠️ **ده الإصلاح.** قبله كان بيرجّع None والحساب بيدخل عادي.
    """
    reason = _check(fake_supabase, is_active=False)
    assert reason, 'حساب موقوف عدّى من التوثيق'
    assert 'موقوف' in reason


def test_the_two_reasons_are_different(client, fake_supabase):
    """
    «مقفول» بيتفهم إن فيه إجراء تأديبي، و«موقوف» إن الحساب اتشال من
    الخدمة. اللي بيتصل بالأدمن محتاج يقول الجملة الصح.
    """
    assert _check(fake_supabase, is_locked=True) != _check(fake_supabase, is_active=False)


def test_missing_column_does_not_lock_everyone_out(client, fake_supabase):
    """
    ⚠️ أخطر حالة في الملف ده.

    لو `is_active` مش موجود في الرد (سكيما قديمة، أو الـ`select`
    اتغيّر)، القيمة بتبقى `None`. لو الفحص كان `not row.get(...)`
    كان هيقفل **كل** الموظفين بره النظام في نفس اللحظة — عطل كامل
    من عمود ناقص. عشان كده الفحص `is False` بالتحديد.
    """
    core._locked_cache.clear()
    fake_supabase.set_table_default('employees', {'id': 'test-user-id', 'is_locked': False})
    assert core._is_user_locked('test-user-id') is None


def test_read_failure_opens_not_closes(client, fake_supabase, monkeypatch):
    """
    عطل في قراءة الحساب مايوقّفش الفريق كله. القفل الحقيقي بيتفحص
    تاني بعد ٣٠ ثانية لما الكاش يخلص.
    """
    core._locked_cache.clear()

    def boom(*a, **k):
        raise RuntimeError('القاعدة مش راضية ترد')

    monkeypatch.setattr(core.db, 'table', boom)
    assert core._is_user_locked('test-user-id') is None


def test_account_without_employee_row_is_refused_when_required(client, fake_supabase, monkeypatch):
    """
    ⚠️ نسخة عميل بتشارك مشروع الدخول مع ديمو برق: حساب الديمو بيعدّي
    التوكن عادي، ومالوش سجل موظف في قاعدة العميل. لو عدّى، يشوف
    بيانات العميل. `single()` على صف مش موجود كان بيرمي استثناء،
    والاستثناء بيفتح — فالحالة دي كانت بتعدّي.
    """
    core._locked_cache.clear()
    monkeypatch.setattr(core, 'REQUIRE_EMPLOYEE_ROW', True)
    fake_supabase.set_table_default('employees', [])
    assert core._is_user_locked('test-user-id')


def test_missing_employee_row_still_allowed_by_default(client, fake_supabase, monkeypatch):
    """نسخة الصائب ماتتغيّرش: الفحص مقفول إلا لو اتفتح صراحةً."""
    core._locked_cache.clear()
    monkeypatch.setattr(core, 'REQUIRE_EMPLOYEE_ROW', False)
    fake_supabase.set_table_default('employees', [])
    assert core._is_user_locked('test-user-id') is None
