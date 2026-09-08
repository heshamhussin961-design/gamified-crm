"""صائب: المخزون، الذاكرة، المرفقات، اللغة، والافتتاحية الصباحية."""

import base64
import json

import agent_tools


# ═══════════════ المخزون ═══════════════

def test_inventory_tools_are_registered():
    """كانت تسع أدوات مافيهاش ولا واحدة بتوصل للعقارات."""
    names = {x['function']['name'] for x in agent_tools.schemas_for('admin')}
    assert {'inventory_overview', 'search_inventory', 'offplan_projects'} <= names


def test_inventory_overview_counts_available_only(monkeypatch):
    listings = [
        {'status': 'available', 'property_type': 'apartment',
         'listing_type': 'sale', 'price': 2000000, 'district': 'Marina'},
        {'status': 'available', 'property_type': 'villa',
         'listing_type': 'rent', 'price': 300000, 'district': 'JVC'},
        {'status': 'sold', 'property_type': 'apartment',
         'listing_type': 'sale', 'price': 9000000, 'district': 'Marina'},
    ]

    class _Q:
        def __init__(self, rows):
            self.data = rows

        def select(self, *a, **k):
            return self

        def limit(self, *a, **k):
            return self

        def execute(self):
            return self

    def fake_table(name):
        return _Q(listings if name == 'listings' else [])

    monkeypatch.setattr(agent_tools.db, 'table', fake_table)
    out = agent_tools.inventory_overview()
    assert out['listings_total'] == 3
    assert out['available'] == 2
    # المباع مايدخلش في السعر الأعلى
    assert out['price_max'] == 2000000
    assert out['available_by_deal'] == {'sale': 1, 'rent': 1}


# ═══════════════ الصلاحيات ═══════════════

def test_inventory_visible_to_sales_agent():
    """المخزون مشترك — المندوب لازم يشوفه زي المدير."""
    names = {x['function']['name'] for x in agent_tools.schemas_for('sales_agent')}
    assert 'search_inventory' in names


def test_manager_does_not_get_self_tools():
    names = {x['function']['name'] for x in agent_tools.schemas_for('admin')}
    assert 'my_leads' not in names
    assert 'team_performance' in names


# ═══════════════ الذاكرة والمرفقات ═══════════════

def test_memory_helpers_survive_db_failure(monkeypatch):
    """فشل الذاكرة مايوقفش الشات — ذاكرة ناقصة أحسن من رد مش بيوصل."""
    from modules import agent_chat

    def boom(*a, **k):
        raise RuntimeError('القاعدة واقعة')

    monkeypatch.setattr(agent_chat.db, 'table', boom)
    assert agent_chat._load_memory('u1') == []
    agent_chat._save_memory('u1', 'user', 'أهلاً')      # لازم ماترميش


def test_attachment_rejects_oversized_image():
    from modules import agent_chat

    big = base64.b64encode(b'x' * (6 * 1024 * 1024)).decode()
    text, err = agent_chat._read_attachment({'image': big})
    assert not text and 'كبيرة' in err


def test_attachment_reads_data_url(monkeypatch):
    from modules import agent_chat
    import ai_client

    seen = {}

    def fake_read(blob, mime, prompt):
        seen['mime'] = mime
        seen['len'] = len(blob)
        return 'نوع المرفق: لقطة شاشة · إجمالي الليدز ١٠٧٧٩'

    monkeypatch.setattr(ai_client, 'read_media', fake_read)
    url = 'data:image/png;base64,' + base64.b64encode(b'PNGDATA').decode()
    text, err = agent_chat._read_attachment({'image': url})
    assert err is None
    assert '١٠٧٧٩' in text
    assert seen['mime'] == 'image/png'      # النوع اتقرا من الـdata URL
    assert seen['len'] == 7


def test_no_attachment_is_not_an_error():
    from modules import agent_chat
    assert agent_chat._read_attachment({}) == ('', None)


# ═══════════════ الافتتاحية الصباحية ═══════════════

def test_briefing_notify_needs_cron_secret(client):
    res = client.post('/api/agent/briefing/notify',
                      headers={'X-Cron-Secret': 'wrong'})
    assert res.status_code == 403


def test_briefing_notify_stays_quiet_when_nothing_matters(
        client, admin_supabase, monkeypatch):
    """مفيش حاجة تستاهل → مفيش إشعار. الضوضاء بتقتل الإشعارات كلها."""
    import os

    import agent_brain
    monkeypatch.setattr(agent_brain, 'suggestions',
                        lambda *a, **k: [{'key': 'none', 'text': 'كله تمام'}])
    monkeypatch.setitem(os.environ, 'CRON_SECRET', 'sekret')
    res = client.post('/api/agent/briefing/notify',
                      headers={'X-Cron-Secret': 'sekret'})
    assert res.status_code == 200
    assert json.loads(res.data)['data']['sent'] == 0
