"""Tests for keep-alive ping + data-retention cleanup (free-tier helpers)."""


def test_keepalive_pings_db(client, fake_supabase):
    res = client.get('/api/keepalive')
    assert res.status_code == 200
    body = res.get_json()
    assert body['status'] == 'ok'
    assert body['db'] is True


def test_cleanup_requires_secret_set(client, fake_supabase, monkeypatch):
    monkeypatch.delenv('CRON_SECRET', raising=False)
    res = client.post('/api/admin/cleanup',
                      headers={'X-Requested-With': 'XMLHttpRequest'},
                      json={})
    assert res.status_code == 400  # secret not configured


def test_cleanup_rejects_wrong_secret(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 'topsecret')
    res = client.post('/api/admin/cleanup',
                      headers={'X-Cron-Secret': 'wrong', 'X-Requested-With': 'XMLHttpRequest'},
                      json={})
    assert res.status_code == 403


def test_cleanup_deletes_old_rows(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 'topsecret')
    res = client.post('/api/admin/cleanup',
                      headers={'X-Cron-Secret': 'topsecret'},
                      json={'message_days': 90, 'log_days': 30})
    assert res.status_code == 200
    body = res.get_json()
    assert 'whatsapp_messages' in body['data']['cleaned']
    # delete was issued for the heavy tables
    deletes = [c for c in fake_supabase.calls() if c.get('op') == 'delete']
    assert len(deletes) >= 3
