"""Transport guards: the dedicated number cannot start unsolicited conversations."""
import pytest


def test_locked_dedicated_channel_blocks_every_unsolicited_send(monkeypatch):
    import wa_gateway
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', 'dedicated')
    monkeypatch.setenv('WA_SEND_ONLY_QUAL', '1')
    calls = []
    monkeypatch.setattr(wa_gateway, '_post', lambda *args: calls.append(args) or {'ok': True})
    for reason in ('qual', 'bot', 'other', 'outreach', 'escalation', 'inbound_reply'):
        assert not wa_gateway.send_message('dedicated', 'customer', 'hello', reason=reason)['ok']
    assert calls == []
    assert wa_gateway.send_message('dedicated', 'customer', 'owner clicked send', reason='manual')['ok']


def test_authorized_reply_permit_is_bound_to_exact_inbound_job(monkeypatch):
    import wa_gateway
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', 'dedicated')
    monkeypatch.setenv('WA_SEND_ONLY_QUAL', '1')
    monkeypatch.setattr(wa_gateway, '_post', lambda *args: {'ok': True, 'message_id': 'accepted'})
    permit = {'account_id': 'dedicated', 'to': 'customer', 'text': 'answer', 'job_id': 'job'}
    with wa_gateway.inbound_reply_permit(**permit):
        assert wa_gateway.send_message('dedicated', 'customer', 'answer', reason='inbound_reply')['ok']
        for account, recipient, body in [('other', 'customer', 'answer'), ('dedicated', 'other', 'answer'), ('dedicated', 'customer', 'changed')]:
            assert not wa_gateway.send_message(account, recipient, body, reason='inbound_reply')['ok']
    assert not wa_gateway.send_message('dedicated', 'customer', 'answer', reason='inbound_reply')['ok']


def test_legacy_channel_keeps_existing_qualification_policy(monkeypatch):
    import wa_gateway
    monkeypatch.delenv('WA_INBOUND_ONLY_ACCOUNT_ID', raising=False)
    monkeypatch.setenv('WA_SEND_ONLY_QUAL', '1')
    monkeypatch.setattr(wa_gateway, '_post', lambda *args: {'ok': True})
    assert wa_gateway.send_message('old', 'customer', 'question', reason='qual')['ok']
    assert not wa_gateway.send_message('old', 'customer', 'unsolicited', reason='bot')['ok']


def test_dedicated_webhook_keeps_secret_and_bypasses_legacy_routes(client, monkeypatch):
    import wa_inbound_only
    from modules import messaging
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', 'dedicated')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'new-company')
    monkeypatch.setenv('WA_GATEWAY_SECRET', 'test-only-secret')
    seen = []
    monkeypatch.setattr(wa_inbound_only, 'ingest', lambda org, data: seen.append((org, data)) or {'stored': True})
    monkeypatch.setattr(messaging, '_wa_upsert_chat', lambda *a: pytest.fail('Legacy responder entered'))
    body = {'account_id': 'dedicated', 'wa_msg_id': 'synthetic'}
    assert client.post('/api/wa/gateway/inbound', json=body).status_code == 401
    assert seen == []
    assert client.post('/api/wa/gateway/inbound', json=body, headers={'X-Gateway-Secret': 'test-only-secret'}).status_code == 200
    assert seen == [('new-company', body)]


def test_dedicated_manual_failure_does_not_record_fake_outbound(client, admin_supabase, monkeypatch):
    import wa_gateway
    import wa_inbound_only
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', 'dedicated')
    monkeypatch.setattr(wa_gateway, 'send_message', lambda *a, **k: {'ok': False})
    monkeypatch.setattr(wa_inbound_only, 'ingest', lambda *a: pytest.fail('Failed send was recorded'))
    result = client.post('/api/wa/send', headers={'Authorization': 'Bearer fake-token'}, json={'account_id': 'dedicated', 'to': '971500000001', 'text': 'Hello'})
    assert result.status_code == 503


def test_dedicated_manual_success_records_actual_id_and_takeover(client, admin_supabase, monkeypatch):
    import wa_gateway
    import wa_inbound_only
    monkeypatch.setenv('WA_INBOUND_ONLY_ACCOUNT_ID', 'dedicated')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'company')
    monkeypatch.setattr(wa_gateway, 'send_message', lambda *a, **k: {'ok': True, 'message_id': 'actual-id'})
    saved = []
    monkeypatch.setattr(wa_inbound_only, 'ingest', lambda org, data: saved.append((org, data)))
    result = client.post('/api/wa/send', headers={'Authorization': 'Bearer fake-token'}, json={'account_id': 'dedicated', 'to': '971500000001', 'text': 'Hello'})
    assert result.status_code == 200
    assert saved[0][0] == 'company'
    assert saved[0][1]['direction'] == 'outbound'
    assert saved[0][1]['wa_msg_id'] == 'actual-id'
    assert saved[0][1]['chat_jid'] == '971500000001@s.whatsapp.net'
