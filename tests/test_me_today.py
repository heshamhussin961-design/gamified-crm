"""
قايمة شغل النهاردة — `/api/me/today`.

المشكلة اللي بتحلها
───────────────────
داشبورد المندوب كان بيرد على «إيه اللي حصل؟» بعدّادات (كام جديد،
كام تواصل، كام ميتنج) وسايب «أعمل إيه دلوقتي؟» من غير إجابة.

النتيجة إن أصعب قرار في اليوم — ابدأ منين — كان متروك للمندوب
يقرره كل صباح من جدول فيه آلاف الصفوف. والقرار ده هو أكتر حاجة
بتتأجّل.

المسار بيرجّع تلات دلاء مرتّبة بالإلحاح، كلها من أعمدة موجودة
أصلاً — من غير جدول جديد ولا هجرة.
"""
import pytest


@pytest.fixture
def leads(fake_supabase):
    """ليدز وهمية — الفيك بيرجّعها لكل استعلام على `leads`."""
    fake_supabase.set_table_default('leads', [
        {'id': 'L1', 'name': 'أحمد', 'phone': '0501', 'status': 'new',
         'contact_count': 0, 'followup_deadline': None,
         'updated_at': None, 'assigned_at': None},
        {'id': 'L2', 'name': 'سارة', 'phone': '0502', 'status': 'contacted',
         'contact_count': 3, 'followup_deadline': None,
         'updated_at': None, 'assigned_at': None},
    ])
    return fake_supabase


def _get(client):
    return client.get('/api/me/today', headers={'Authorization': 'Bearer t'})


# ═══════════ الشكل ═══════════

def test_returns_the_three_buckets(client, leads):
    r = _get(client)
    assert r.status_code == 200
    d = r.get_json()['data']
    for key in ('urgent', 'untouched', 'stale'):
        assert key in d, key
    assert 'total' in d


def test_requires_auth(client, fake_supabase):
    assert client.get('/api/me/today').status_code == 401


# ═══════════ منع التكرار ═══════════

def test_a_lead_appears_in_only_one_bucket(client, leads):
    """
    ⚠️ الليد الواحد ممكن يستوفي أكتر من شرط: جديد **و** راكد.

    من غير منع التكرار، القايمة بتعرض نفس الاسم مرتين والعدد
    بيكدب — والمندوب بيضيّع وقت يفتح نفس الليد تاني.

    الفيك بيرجّع نفس الصفوف لكل الاستعلامات، فده أوضح سيناريو
    للتكرار.
    """
    d = _get(client).get_json()['data']
    ids = ([x['id'] for x in d['urgent']]
           + [x['id'] for x in d['untouched']]
           + [x['id'] for x in d['stale']])
    assert len(ids) == len(set(ids)), 'ليد اتكرر في أكتر من دلو: %r' % (ids,)


def test_total_matches_what_is_actually_listed(client, leads):
    """العدد المعروض لازم يساوي المعروض فعلاً — مش مجموع قبل التنقية."""
    d = _get(client).get_json()['data']
    listed = len(d['urgent']) + len(d['untouched']) + len(d['stale'])
    assert d['total'] == listed


# ═══════════ العزل: ليدزي أنا بس ═══════════

def test_only_my_own_leads_are_queried(client, leads):
    """
    ⚠️ ده مسار شخصي — لازم يفلتر على الموظف نفسه.

    من غير الفلتر ده المندوب بيشوف شغل زمايله في أول شاشة بيفتحها.
    """
    _get(client)
    # الفيك مابيسجّلش اسم الجدول مع النداء، فبنتعرّف على استعلامات
    # الليدز من الفلتر نفسه — وهو اللي بنختبره أصلاً.
    lead_calls = [c for c in leads.calls()
                  if c.get('op') == 'select' and 'assigned_to' in (c.get('filters') or {})]
    assert len(lead_calls) == 3,         'المتوقع ٣ استعلامات (دلو لكل نوع) — لقينا %d' % len(lead_calls)
    for c in lead_calls:
        assert c['filters'].get('assigned_to') == 'test-user-id', c['filters']
        assert c['filters'].get('is_active') is True, c['filters']


# ═══════════ الواجهة موصّلة ═══════════

def test_frontend_consumes_the_endpoint(admin_ui_src):
    """
    مسار من غير مستهلك = ميزة مخفية. ده بالظبط اللي حصل مع مؤقّت
    المتابعة، والاختبار ده بيمنع تكرارها هنا.
    """
    ui = admin_ui_src()
    assert '/api/me/today' in ui
    assert 'renderTodayPanel' in ui
    assert 'today-panel' in ui


def test_panel_has_an_empty_state(admin_ui_src):
    """لو مفيش شغل متأخر، لازم رسالة واضحة مش مربع فاضي."""
    ui = admin_ui_src()
    assert 'مفيش حاجة متأخرة عليك' in ui


def test_panel_reports_its_own_failure(admin_ui_src):
    """
    ⚠️ لو النداء فشل والمكان فضل فاضي، المندوب بيفتكر إن مفيش شغل
    عليه — وده أسوأ بكتير من رسالة خطأ.
    """
    ui = admin_ui_src()
    assert 'مقدرناش نحمّل قايمة النهاردة' in ui
