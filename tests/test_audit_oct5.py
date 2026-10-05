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
