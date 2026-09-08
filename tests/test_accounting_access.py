"""
صلاحيات موديول الحسابات — مين يشوف فلوس مين.

الموديول ده كان أقل حاجة متغطية في النظام (١٦٪) وهو اللي بيمسك
الفلوس: المصروفات، الإيرادات، الصفقات، العمولات، ودفتر الحسابات.

⚠️ **ليه ده مهم بالذات.** التعليقات في `modules/accounting.py`
بتوثّق تسريب حقيقي حصل: `/api/transactions` كان مفتوح بـ
`@require_auth` بس من غير أي فلترة، فأي مندوب كان بيشوف مبلغ
وعمولة **كل** صفقة في الشركة — اتقاس: مندوب واحد شاف ٥٥ صفقة
و2,702,194 د.إ إجمالي عمولات. الإصلاح موجود (`_can_see_all_transactions`)
لكن ماكانش عليه ولا اختبار واحد يمنع رجوعه.

كل اختبار هنا بيسأل سؤال واحد: الدور ده بيعدّي ولا لأ.
"""

import pytest

from modules.accounting import ACCOUNTING_EMAIL

AUTH = {'Authorization': 'Bearer fake-token'}


def _as(fake, role, email='someone@al-saeb-crm.online'):
    fake.set_table_default('employees',
                           {'id': 'test-user-id', 'role': role, 'email': email})


# ── الأدوار اللي المفروض تعدّي ──

PRIVILEGED = ['admin', 'owner', 'accountant']
UNPRIVILEGED = ['sales_agent', 'telesales', 'marketing']


@pytest.mark.parametrize('role', PRIVILEGED)
def test_privileged_roles_reach_the_ledger(client, fake_supabase, role):
    _as(fake_supabase, role)
    res = client.get('/api/accounts/overview', headers=AUTH)
    assert res.status_code != 403, f'{role} المفروض يشوف دفتر الحسابات'


@pytest.mark.parametrize('role', UNPRIVILEGED)
def test_sales_roles_are_kept_out_of_the_ledger(client, fake_supabase, role):
    _as(fake_supabase, role)
    res = client.get('/api/accounts/overview', headers=AUTH)
    assert res.status_code == 403, f'{role} مالوش دعوة بدفتر الحسابات'


# ── المصروفات ──

@pytest.mark.parametrize('role', UNPRIVILEGED)
def test_sales_roles_cannot_read_expenses(client, fake_supabase, role):
    _as(fake_supabase, role)
    assert client.get('/api/expenses', headers=AUTH).status_code == 403


@pytest.mark.parametrize('role', UNPRIVILEGED)
def test_sales_roles_cannot_create_expenses(client, fake_supabase, role):
    _as(fake_supabase, role)
    res = client.post('/api/expenses',
                      json={'amount': 500, 'category': 'rent'}, headers=AUTH)
    assert res.status_code == 403


@pytest.mark.parametrize('role', PRIVILEGED)
def test_accountant_and_admins_can_read_expenses(client, fake_supabase, role):
    """إثبات إن البوابة مش بترفض الكل — وإلا الاختبارات اللي فوق بلا معنى."""
    _as(fake_supabase, role)
    assert client.get('/api/expenses', headers=AUTH).status_code != 403


def test_the_accounting_email_passes_whatever_the_role_says(client, fake_supabase):
    """المحاسب الحالي بيعدّي بالإيميل لحد ما دوره يتظبّط في القاعدة."""
    _as(fake_supabase, 'sales_agent', email=ACCOUNTING_EMAIL)
    assert client.get('/api/expenses', headers=AUTH).status_code != 403


# ── الإيرادات ──

@pytest.mark.parametrize('role', UNPRIVILEGED)
def test_sales_roles_cannot_read_revenues(client, fake_supabase, role):
    _as(fake_supabase, role)
    assert client.get('/api/revenues', headers=AUTH).status_code == 403


@pytest.mark.parametrize('role', PRIVILEGED)
def test_privileged_roles_can_read_revenues(client, fake_supabase, role):
    _as(fake_supabase, role)
    assert client.get('/api/revenues', headers=AUTH).status_code != 403


# ── الصفقات: التسريب اللي حصل فعلاً ──

def test_agent_does_not_get_the_whole_company_transaction_list(client, fake_supabase):
    """
    ⚠️ ده الاختبار اللي كان ناقص لما التسريب حصل.

    المندوب يقدر يفتح `/api/transactions` (صفقاته هو)، بس
    **مايوصلش** لقايمة الشركة كلها. الفحص هنا على `_can_see_all_transactions`
    مش على كود الرد.
    """
    import modules.accounting as acc
    import app
    _as(fake_supabase, 'sales_agent')
    with app.app.test_request_context('/api/transactions', headers=AUTH):
        from flask import request
        request.user_id = 'test-user-id'
        assert acc._can_see_all_transactions() is False


@pytest.mark.parametrize('role', PRIVILEGED + ['manager'])
def test_managers_and_up_do_see_all_transactions(client, fake_supabase, role):
    import modules.accounting as acc
    import app
    _as(fake_supabase, role)
    with app.app.test_request_context('/api/transactions', headers=AUTH):
        from flask import request
        request.user_id = 'test-user-id'
        assert acc._can_see_all_transactions() is True


# ── سلوك الأعطال ──

def test_a_broken_lookup_denies_instead_of_allowing(client, fake_supabase, monkeypatch):
    """
    لو قراءة الدور فشلت، البوابة لازم تقفل مش تفتح.

    ده الفرق بين عطل وتسريب: نظام بيفتح وقت العطل بيبقى قابل
    للفتح بالعطل.
    """
    import modules.accounting as acc
    import app

    class Boom:
        def table(self, *a, **k):
            raise RuntimeError('القاعدة واقعة')

    monkeypatch.setattr(acc, 'db', Boom())
    with app.app.test_request_context('/api/expenses', headers=AUTH):
        from flask import request
        request.user_id = 'test-user-id'
        assert acc._is_accountant() is False
        assert acc._can_view_accounts() is False
        assert acc._my_role_here() is None
