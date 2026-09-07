# -*- coding: utf-8 -*-
"""
الحسابات لحسين وحده — إضافة/تعديل/حذف/قفل.

الخلفية: يوم ٤ سبتمبر ٢٠٢٦ دور ريم اتحوّل من `sales_agent` لـ`admin`
من شاشة «تعديل موظف»، وفضلت شايفة ليدز الفريق كله لحد ما اتكشف من
سجل التدقيق. الفحص القديم كان بالدور — وأي أدمن كان بيعدّي منه.
"""
import pytest


OWNER = 'hussein@al-saeb-crm.online'
# `csrf_check` بيرفض أي طلب مغيّر من غير الهيدر ده
AUTH = {'Authorization': 'Bearer fake-token'}


def _as(fake, email, role='admin'):
    """يخلّي المستخدم الحالي بالإيميل والدور دول."""
    fake.set_table_default('employees',
                           {'id': 'test-user-id', 'role': role, 'email': email})


@pytest.mark.parametrize('method,path,body', [
    ('post',   '/api/admin/employees',            {'email': 'x@y.z',
                                                   'password': 'abcd1234',
                                                   'full_name': 'x'}),
    ('patch',  '/api/admin/employees/other-id',   {'role': 'admin'}),
    ('delete', '/api/admin/employees/other-id',   None),
    ('post',   '/api/admin/employees/other-id/lock',   {}),
    ('post',   '/api/admin/employees/other-id/unlock', {}),
])
def test_non_owner_blocked(client, fake_supabase, method, path, body):
    """أدمن مش حسين = ٤٠٣ ورسالة «كلّم حسين»."""
    _as(fake_supabase, 'someone.else@al-saeb-crm.online')
    res = getattr(client, method)(path, json=body, headers=AUTH)
    assert res.status_code == 403
    assert 'حسين' in res.get_json().get('message', '')


def test_owner_passes_the_gate(client, fake_supabase):
    """حسين مابيتقفلش — الرد مش ٤٠٣ (نجح أو فشل لسبب تاني)."""
    _as(fake_supabase, OWNER)
    res = client.patch('/api/admin/employees/other-id', json={'title': 'x'}, headers=AUTH)
    assert res.status_code != 403


def test_self_edit_allowed_but_not_role(client, fake_supabase):
    """أي موظف يعدّل بياناته هو — من غير الدور ولا الإيميل ولا الباسورد."""
    _as(fake_supabase, 'agent@al-saeb-crm.online', role='sales_agent')

    ok = client.patch('/api/admin/employees/test-user-id', json={'full_name': 'اسمي'}, headers=AUTH)
    assert ok.status_code != 403

    for field, value in (('role', 'owner'), ('email', 'new@x.z'), ('password', 'abcd1234')):
        res = client.patch('/api/admin/employees/test-user-id', json={field: value},
                           headers=AUTH)
        assert res.status_code == 403, f'{field} المفروض متتقفلش'
        assert 'حسين' in res.get_json().get('message', '')

def test_owner_role_passes_too(client, fake_supabase):
    """الصلاحية بقت للرتبة كمان مش لإيميل حسين وحده (٧ سبتمبر ٢٠٢٦)."""
    _as(fake_supabase, 'another.owner@al-saeb-crm.online', role='owner')
    res = client.patch('/api/admin/employees/other-id', json={'title': 'x'}, headers=AUTH)
    assert res.status_code != 403


def test_manager_still_blocked(client, fake_supabase):
    _as(fake_supabase, 'manager@al-saeb-crm.online', role='manager')
    res = client.post('/api/admin/employees/other-id/lock', json={}, headers=AUTH)
    assert res.status_code == 403

# ─── تحميل البيانات (٧ سبتمبر ٢٠٢٦) ───
#
# «أي حد يضيف عادي بس ميحملش أي داتا من السيستم».

def test_exports_blocked_for_non_owner(client, fake_supabase):
    _as(fake_supabase, 'agent@al-saeb-crm.online', role='sales_agent')
    for path in ('/api/admin/leads/export', '/api/accounts/transactions.csv'):
        res = client.get(path, headers=AUTH)
        assert res.status_code == 403, path


def test_exports_open_for_owner(client, fake_supabase):
    _as(fake_supabase, OWNER, role='owner')
    for path in ('/api/admin/leads/export', '/api/accounts/transactions.csv'):
        res = client.get(path, headers=AUTH)
        assert res.status_code != 403, path
