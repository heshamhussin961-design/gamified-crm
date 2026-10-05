"""
حرّاس إصلاحات تقرير المراجعة (٥ أكتوبر ٢٠٢٦).

١) الـwebhook مايوصلش لأي عنوان داخلي (SSRF) — لا وقت الإضافة ولا وقت الإرسال.
٢) التراجع عن التوزيع ممنوع في وضع المراقبة زي التوزيع نفسه.
٣) /api/health العام مايعرّفش نسخة ولا مسارات.
"""
import contextlib
import socket
import time

import pytest

from core import webhook_url_problem


def _resolve_to(monkeypatch, ip):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: [(2, 1, 6, '', (ip, 443))])


@pytest.mark.parametrize('ip', ['127.0.0.1', '10.0.0.5', '172.18.0.3', '192.168.1.1',
                                '169.254.169.254', '::1', '0.0.0.0'])
def test_webhook_blocks_internal_addresses(monkeypatch, ip):
    _resolve_to(monkeypatch, ip)
    assert webhook_url_problem('https://evil.example.com/hook')


def test_webhook_allows_public_https(monkeypatch):
    _resolve_to(monkeypatch, '93.184.216.34')
    assert webhook_url_problem('https://hooks.example.com/x') is None


@pytest.mark.parametrize('url', ['http://hooks.example.com/x', 'ftp://x.com', 'https://', '',
                                 'https://user:pw@hooks.example.com/x'])
def test_webhook_rejects_bad_urls(monkeypatch, url):
    _resolve_to(monkeypatch, '93.184.216.34')
    assert webhook_url_problem(url)


def test_create_webhook_refuses_internal(client, admin_supabase, monkeypatch):
    _resolve_to(monkeypatch, '127.0.0.1')
    r = client.post('/api/webhooks', json={'url': 'https://postgrest.local/x'},
                    headers={'Authorization': 'Bearer fake-token'})
    assert r.status_code == 400
    assert not any(c.get('op') == 'insert' and c.get('table') == 'webhooks'
                   for c in admin_supabase.calls())


def test_undo_distribution_blocked_when_observing(client, admin_supabase):
    with contextlib.suppress(Exception):
        import core
        with core._settings_lock:
            core._settings_cache['agent_mode'] = ({'mode': 'observe'}, time.time() + 3600)
    r = client.post('/api/agent/act', json={'key': 'undo_distribution'},
                    headers={'Authorization': 'Bearer fake-token'})
    assert r.status_code != 200 or 'مراقبة' in (r.get_json() or {}).get('message', '')
    assert not any(c.get('op') == 'update' and c.get('table') == 'leads' for c in admin_supabase.calls())


def test_public_health_is_minimal(client):
    body = client.get('/api/health').get_json()
    assert body == {'status': 'online'}


def test_agent_ask_stream_sends_status_then_same_answer(client, admin_supabase, monkeypatch):
    """`stream: true`: سطور حالة مع كل أداة، وفي الآخر نفس الرد اللي المسار العادي بيرجّعه."""
    import json as _json

    import ai_client
    step = {'n': 0}

    def two_steps(messages, tools, **kw):
        step['n'] += 1
        if step['n'] == 1:
            return {'text': '', 'error': None,
                    'tool_calls': [{'id': 'c1', 'name': 'propose_distribute_leads', 'arguments': {}}],
                    'raw_message': {'role': 'assistant', 'content': None, 'tool_calls': [{
                        'id': 'c1', 'type': 'function',
                        'function': {'name': 'propose_distribute_leads', 'arguments': '{}'}}]}}
        return {'text': 'جاهز', 'tool_calls': [], 'raw_message': None, 'error': None}

    monkeypatch.setenv('OPENAI_API_KEY', 'sk-test')
    monkeypatch.setattr(ai_client, 'call_with_tools', two_steps)
    res = client.post('/api/agent/ask', json={'message': 'وزّع', 'stream': True},
                      headers={'Authorization': 'Bearer t', 'X-Requested-With': 'XMLHttpRequest'})
    assert res.mimetype == 'application/x-ndjson'
    lines = [_json.loads(x) for x in res.get_data(as_text=True).splitlines() if x.strip()]
    assert any('status' in x for x in lines[:-1])
    assert lines[-1]['done'] is True
    assert lines[-1]['data']['reply'] == 'جاهز'
    assert lines[-1]['data']['confirmations'][0]['key'] == 'distribute_batch'


def test_single_org_fallback_gives_context_without_auth(monkeypatch):
    """كرون/ويبهوك على سيرفر بشركة واحدة: مع MULTI_TENANT الاستعلام بياخد الشركة الافتراضية."""
    import core
    monkeypatch.setattr(core, 'MULTI_TENANT', True)
    monkeypatch.setattr(core, 'DEFAULT_ORG_ID', 'org-1')
    monkeypatch.setattr(core, '_default_ok', True)
    core.clear_tenant()
    q = core.db.table('leads')
    assert isinstance(q, core._ScopedQuery)
    assert core.get_tenant() == 'org-1'
    core.clear_tenant()


def test_fallback_refused_when_more_than_one_org(monkeypatch):
    """أكتر من شركة → مفيش افتراضي، والاستعلام من غير سياق بيترفض زي الأول."""
    import core
    monkeypatch.setattr(core, 'MULTI_TENANT', True)
    monkeypatch.setattr(core, 'DEFAULT_ORG_ID', 'org-1')
    monkeypatch.setattr(core, '_default_ok', False)
    core.clear_tenant()
    with pytest.raises(core.TenantContextMissing):
        core.db.table('leads')
