"""
عزل المستأجرين — الاختبارات اللي بتثبت إن شركة مبتشوفش بيانات شركة تانية.

الـseam هنا هو بروكسي `db` في core.py. كل الـ535 استعلام في
النظام بيعدّي منه، فلو الفلتر اتحقن هناك يبقى **مستحيل** ننسى
organization_id في استعلام — بدل ما نعتمد على إن ٥٣٥ سطر كلهم مكتوبين صح.

الاختبارات دي هي الدليل. لو واحد منهم وقع، فيه تسريب.
"""
import pytest

import core


@pytest.fixture
def tenant_mode(monkeypatch):
    """يشغّل وضع تعدد المستأجرين (مطفي افتراضيًا للتوافق مع النشر الحالي)."""
    monkeypatch.setattr(core, 'MULTI_TENANT', True, raising=False)
    yield
    core.clear_tenant()


def _last_call(fake):
    return fake.calls()[-1]


# ═══════════ القراءة ═══════════

def test_select_is_scoped_to_current_org(client, fake_supabase, tenant_mode):
    """أي قراءة لازم تتفلتر بالشركة الحالية أوتوماتيك."""
    core.set_tenant('org-A')
    core.db.table('leads').select('*').execute()

    assert _last_call(fake_supabase)['filters'].get('organization_id') == 'org-A', \
        'القراءة اتنفّذت من غير فلتر الشركة — ده تسريب'


def test_org_a_cannot_see_org_b_rows(client, fake_supabase, tenant_mode):
    """نفس الاستعلام بالظبط لشركتين لازم يطلع بفلترين مختلفين."""
    core.set_tenant('org-A')
    core.db.table('leads').select('*').eq('status', 'new').execute()
    a = _last_call(fake_supabase)['filters']

    core.set_tenant('org-B')
    core.db.table('leads').select('*').eq('status', 'new').execute()
    b = _last_call(fake_supabase)['filters']

    assert a.get('organization_id') == 'org-A'
    assert b.get('organization_id') == 'org-B'
    assert a['organization_id'] != b['organization_id']


def test_explicit_org_id_cannot_be_overridden(client, fake_supabase, tenant_mode):
    """
    لو كود (أو مهاجم) حاول يمرّر org_id بنفسه، السياق الحالي هو اللي يكسب.
    من غير ده، أي endpoint بياخد org_id من المستخدم بيبقى ثغرة.
    """
    core.set_tenant('org-A')
    core.db.table('leads').select('*').eq('organization_id', 'org-B').execute()

    assert _last_call(fake_supabase)['filters']['organization_id'] == 'org-A', \
        'اتغلب على فلتر الشركة — ثغرة تصعيد صلاحيات'


# ═══════════ الكتابة ═══════════

def test_insert_stamps_current_org(client, fake_supabase, tenant_mode):
    """أي صف جديد لازم يتولد وعليه ختم الشركة."""
    core.set_tenant('org-A')
    core.db.table('leads').insert({'name': 'أحمد', 'phone': '0500000000'}).execute()

    data = _last_call(fake_supabase)['data']
    assert data['organization_id'] == 'org-A'


def test_bulk_insert_stamps_every_row(client, fake_supabase, tenant_mode):
    """الاستيراد الجماعي هو أخطر مكان — صف واحد من غير ختم يبقى يتيم."""
    core.set_tenant('org-A')
    core.db.table('leads').insert([
        {'name': 'أ'}, {'name': 'ب'}, {'name': 'ج'},
    ]).execute()

    rows = _last_call(fake_supabase)['data']
    assert all(r['organization_id'] == 'org-A' for r in rows)


def test_update_is_scoped(client, fake_supabase, tenant_mode):
    """التحديث لازم يتقيّد كمان — مش القراءة بس."""
    core.set_tenant('org-A')
    core.db.table('leads').update({'status': 'contacted'}).eq('id', 'x').execute()

    assert _last_call(fake_supabase)['filters'].get('organization_id') == 'org-A'


def test_delete_is_scoped(client, fake_supabase, tenant_mode):
    """أخطر عملية: حذف من غير فلتر ممكن يمسح بيانات شركة تانية."""
    core.set_tenant('org-A')
    core.db.table('leads').delete().eq('id', 'x').execute()

    assert _last_call(fake_supabase)['filters'].get('organization_id') == 'org-A'


# ═══════════ الجداول المشتركة ═══════════

def test_global_tables_are_not_scoped(client, fake_supabase, tenant_mode):
    """
    جداول زي شجرة المهارات والشارات مشتركة بين كل الشركات.
    لو اتفلترت، هتبقى فاضية للجميع.
    """
    core.set_tenant('org-A')
    core.db.table('skill_nodes').select('*').execute()

    assert 'organization_id' not in _last_call(fake_supabase)['filters']


# ═══════════ فشل آمن ═══════════

def test_query_without_tenant_context_is_refused(client, fake_supabase, tenant_mode):
    """
    من غير سياق شركة، الاستعلام يترفض بدل ما يرجّع بيانات الكل.
    الفشل المفتوح هنا معناه تسريب صامت.
    """
    core.clear_tenant()
    with pytest.raises(core.TenantContextMissing):
        core.db.table('leads').select('*').execute()


def test_single_tenant_mode_stays_unfiltered(client, fake_supabase):
    """
    التوافق مع الخلف: بدون تشغيل الوضع، السلوك زي ما هو بالظبط.
    ده اللي بيخلي النشر الحالي (٩,٦٢٦ ليد) ميتأثرش.
    """
    core.db.table('leads').select('*').execute()
    assert 'organization_id' not in _last_call(fake_supabase)['filters']


# ═══════════ ترتيب الديكوريتور ═══════════

def test_auth_resolves_tenant_before_any_scoped_query(client, fake_supabase, monkeypatch):
    """
    require_auth بيستعلم عن employees (فحص القفل). لو ده حصل قبل
    ما الشركة تتحدد، البروكسي بيرمي TenantContextMissing ومحدش
    يقدر يدخل النظام خالص.

    الباج ده وصل الإنتاج فعلاً: إصلاح غلاف الاستعلامات هو اللي
    كشف إن الترتيب مقلوب من الأصل.
    """
    monkeypatch.setattr(core, 'MULTI_TENANT', True, raising=False)
    core.clear_tenant()
    core._org_cache.clear()

    seen = []
    real_locked = core._is_user_locked

    def spy(uid):
        # وقت فحص القفل لازم تكون الشركة اتحددت خلاص
        seen.append(core.get_tenant())
        return False

    monkeypatch.setattr(core, '_is_user_locked', spy)
    monkeypatch.setattr(core, '_org_for_user', lambda _uid: 'org-A')

    @core.require_auth
    def handler():
        return 'ok'

    with client.application.test_request_context(
        '/x', headers={'Authorization': 'Bearer t'}
    ):
        handler()

    assert seen and seen[0] == 'org-A', \
        'فحص القفل اتنفّذ قبل تحديد الشركة — محدش هيقدر يدخل'
    core.clear_tenant()
    core._is_user_locked = real_locked
