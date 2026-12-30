"""Manual WhatsApp actions use synthetic leads and provider responses only."""
import pytest

AUTH = {'Authorization': 'Bearer fake-token'}


@pytest.mark.parametrize('response,code,state', [
    ({'ok': False, 'skipped': True}, 503, 'skipped'),
    ({'ok': False}, 502, 'failed'),
    ({'ok': True, 'message_id': None}, 409, 'unknown'),
    ({'ok': True, 'message_id': 'fake-id'}, 200, 'sent'),
])
def test_template_action_rewards_only_provider_acceptance(client, admin_supabase, monkeypatch, response, code, state):
    import app
    admin_supabase.set_table_default('leads', [{'id': 'fake', 'phone_clean': '000', 'status': 'new'}])
    admin_supabase.set_table_default('message_templates', [
        {'id': 'example', 'name': 'welcome', 'template_text': 'Test', 'times_used': 1}])
    monkeypatch.setattr(app.whatsapp_client, 'send_template', lambda *a, **k: response)
    monkeypatch.setattr(app, 'score_lead_ml', lambda *_a: None)
    feed = []
    monkeypatch.setattr(app, '_public_feed', lambda *a: feed.append(a))
    res = client.post('/api/actions/whatsapp', headers=AUTH, json={'lead_id': 'fake', 'template_id': 'example'})
    assert res.status_code == code
    assert res.get_json()['success'] is (code == 200)
    if state == 'unknown':
        assert res.get_json()['retryable'] is False
    writes = [c['data'] for c in admin_supabase.calls()
              if c['op'] in ('update', 'insert') and isinstance(c['data'], dict)]
    assert [w['wa_status'] for w in writes if 'wa_status' in w] == [state]
    assert bool(feed) is (code == 200)
    for field in ('times_used', 'contact_count', 'xp_earned'):
        assert any(field in w for w in writes) is (code == 200)
    rewards = [r['name'] for r in admin_supabase.rpc_calls()
               if r['name'] in ('award_xp_and_coins', 'increment_employee_counter')]
    assert len(rewards) == (2 if code == 200 else 0)


@pytest.mark.parametrize('result', [{'ok': False}, {'ok': False, 'skipped': True}, None, {}])
def test_rejected_manual_message_not_logged_as_sent(client, admin_supabase, monkeypatch, result):
    import modules.messaging as m
    monkeypatch.delenv('WA_INBOUND_ONLY_ACCOUNT_ID', raising=False)
    monkeypatch.setattr(m.wa_gateway, 'send_message', lambda *_a, **_k: result)
    res = client.post('/api/wa/send', headers=AUTH,
                      json={'account_id': 'fake', 'to': '000', 'text': 'Example'})
    assert res.status_code == 502
    assert res.get_json()['status'] == 'error'
    assert not any(c['op'] == 'insert' and c['data'].get('body') == 'Example'
                   for c in admin_supabase.calls() if isinstance(c['data'], dict))


def test_signed_meta_status_without_messages_updates_delivery_only(client, fake_supabase, monkeypatch):
    import hashlib
    import hmac
    import json
    import modules.messaging as m
    key = 'synthetic-signature'
    monkeypatch.setattr(m, 'WHATSAPP_APP_SECRET', key)
    items = [{'id': 'fake-id', 'status': 'delivered'}, {'id': '', 'status': 'read'},
             {'id': 'unknown', 'status': 'random'}]
    raw = json.dumps({'entry': [{'changes': [{'value': {'statuses': items}}]}]}).encode()
    sig = hmac.new(key.encode(), raw, hashlib.sha256).hexdigest()
    res = client.post('/api/webhooks/whatsapp', data=raw, content_type='application/json',
                      headers={'X-Hub-Signature-256': 'sha256=' + sig})
    assert res.status_code == 200
    assert res.get_json()['data']['processed'] == 0
    writes = [c for c in fake_supabase.calls() if c['op'] == 'update' and 'wa_status' in c['data']]
    assert len(writes) == 1
    assert writes[0]['data'] == {'wa_status': 'delivered'}
    assert writes[0]['filters']['wa_message_id'] == 'fake-id'
    assert writes[0]['filters']['direction'] == 'outbound'
