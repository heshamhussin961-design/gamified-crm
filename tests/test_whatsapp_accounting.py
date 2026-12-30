"""Local send receipts must distinguish attempts from accepted WhatsApp messages."""
import hashlib
import hmac
import json
from unittest.mock import Mock

import pytest

AUTH = {'Authorization': 'Bearer fake-token'}
ROUTE = '/api/actions/whatsapp'
PHONE = '971500000011'
LEAD = {'id': 'L1', 'status': 'new', 'assigned_to': 'test-user-id', 'phone_clean': PHONE,
        'name': 'Nora', 'contact_count': 2}


@pytest.fixture
def sending(fake_supabase, monkeypatch):
    import alerting
    import app
    import whatsapp_client

    fake_supabase.set_table_default('leads', LEAD)
    fake_supabase.set_table_default('message_templates', [{
        'name': 'welcome', 'template_text': 'Hello {{name}}', 'times_used': 2,
    }])
    send, feed, thread = Mock(), Mock(), Mock()
    monkeypatch.setattr(whatsapp_client, 'send_text', send)
    monkeypatch.setattr(whatsapp_client, 'send_template', send)
    monkeypatch.setattr(app, '_public_feed', feed)
    monkeypatch.setattr(app, 'threading', Mock(Thread=thread))
    monkeypatch.setattr(app, 'get_power_hour_multiplier', lambda: 2)
    monkeypatch.setattr(alerting, 'send', Mock())
    return send, feed, thread


def writes(fake, op):
    return [call['data'] for call in fake.calls() if call['op'] == op]


@pytest.mark.parametrize(('reply', 'wa_status', 'code'), [
    ({'ok': False, 'skipped': True, 'reason': 'credentials_missing'}, 'skipped', 503),
    ({'ok': False, 'status': 400, 'error': {'reason': PHONE}}, 'failed', 502),
    ({'ok': False, 'error': 'request_failed'}, 'unknown', 409),
    ({'ok': False, 'status': 200, 'error': {'message': 'missing_acknowledgement'}}, 'unknown', 409),
    ({'ok': True, 'message_id': '  '}, 'unknown', 409),
    (TimeoutError(PHONE), 'unknown', 409),
])
@pytest.mark.parametrize('template', [False, True])
def test_unconfirmed_attempt_is_audited_once_without_credit(
        client, fake_supabase, sending, caplog, template, reply, wa_status, code):
    send, feed, thread = sending
    if isinstance(reply, Exception):
        send.side_effect = reply
    else:
        send.return_value = reply
    payload = {'template_id': 'T1'} if template else {'message': 'Hello Nora'}
    result = client.post(ROUTE, json={'lead_id': 'L1', **payload}, headers=AUTH)
    assert result.status_code == code
    assert result.json['success'] is False and result.json['retryable'] is False
    assert result.json['wa_status'] == wa_status and 'xp' not in result.json
    send.assert_called_once()
    feed.assert_not_called()
    thread.assert_not_called()
    # Authentication may only update the employee's presence marker.
    assert all(set(row) == {'last_seen_at'} for row in writes(fake_supabase, 'update'))
    rows = writes(fake_supabase, 'insert')
    attempts = [r for r in rows if 'wa_status' in r]
    assert len(attempts) == 1
    assert attempts[0]['wa_status'] == wa_status
    assert attempts[0]['wa_message_id'] is None
    assert attempts[0]['message_text'] == 'Hello Nora'
    assert attempts[0]['lead_id'] == 'L1' and attempts[0]['employee_id'] == 'test-user-id'
    assert not any(r.get('action') == 'whatsapp_sent' for r in rows)
    assert not any(c['name'] in ('award_xp_and_coins', 'increment_employee_counter')
                   for c in fake_supabase.rpc_calls())
    assert PHONE not in str(result.json) + caplog.text + str(rows)


@pytest.mark.parametrize('template', [True, False])
def test_confirmed_send_has_one_contact_and_one_award(client, fake_supabase, sending, template):
    send, feed, thread = sending
    send.return_value = {'ok': True, 'message_id': 'wamid.42', 'data': {'contact': PHONE}}
    payload = {'template_id': 'T1'} if template else {'message': 'Hello Nora'}
    result = client.post(ROUTE, json={'lead_id': 'L1', **payload}, headers=AUTH)
    assert result.status_code == 200 and result.json['success']
    assert result.json['wa_status'] == 'sent' and PHONE not in str(result.json)
    if template:
        send.assert_called_once_with(PHONE, 'welcome', language='ar')
    else:
        send.assert_called_once_with(PHONE, 'Hello Nora')
    feed.assert_called_once()
    thread.return_value.start.assert_called_once()
    rows = writes(fake_supabase, 'insert')
    assert [r['wa_status'] for r in rows if r.get('wa_message_id') == 'wamid.42'] == ['sent']
    assert [r.get('action') for r in rows if 'action' in r] == ['whatsapp_sent']
    updates = writes(fake_supabase, 'update')
    assert [r['times_used'] for r in updates if 'times_used' in r] == ([3] if template else [])
    assert [r['contact_count'] for r in updates if r.get('status') == 'contacted'] == [3]
    assert [r['args']['p_xp'] for r in fake_supabase.rpc_calls() if r['name'] == 'award_xp_and_coins'] == [20]
    assert [r['args']['p_counter'] for r in fake_supabase.rpc_calls()
            if r['name'] == 'increment_employee_counter'] == ['total_messages']


def test_invalid_template_does_not_fall_back_to_text(client, fake_supabase, sending):
    fake_supabase.set_table_default('message_templates', [])
    response = client.post(ROUTE, headers=AUTH, json={'lead_id': 'L1', 'template_id': 'T1', 'message': 'no'})
    assert response.status_code == 404
    sending[0].assert_not_called()


def test_lead_access_is_checked_before_sending(client, fake_supabase, sending):
    fake_supabase.set_table_default('leads', {**LEAD, 'assigned_to': 'someone-else'})
    payload = {'lead_id': 'L1', 'message': 'Hi'}
    assert client.post(ROUTE, json=payload).status_code == 403
    assert client.post(ROUTE, headers={'X-Requested-With': 'XMLHttpRequest'}, json=payload).status_code == 401
    assert client.post(ROUTE, headers=AUTH, json=payload).status_code == 403
    sending[0].assert_not_called()


def test_failed_bot_reply_warning_excludes_recipient_and_error_body(
        client, fake_supabase, sending, monkeypatch, caplog):
    import bot_agents
    from modules import messaging
    import whatsapp_client

    fake_supabase.set_table_default('leads', [{**LEAD, 'assigned_to': None}])
    monkeypatch.setenv('WA_BOT_ENABLED', '1')
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', 'test-only')
    monkeypatch.setattr(messaging, '_is_bot_conversation_active', lambda _phone: True)
    monkeypatch.setattr(messaging, 'fire_webhooks', Mock())
    monkeypatch.setattr(whatsapp_client, 'mark_as_read', Mock())
    monkeypatch.setattr(bot_agents, 'handle_incoming_message', Mock(return_value={'reply': 'private-reply'}))
    sending[0].return_value = {'ok': False, 'error': 'private-error ' + PHONE}
    raw = json.dumps({'from': PHONE, 'text': 'Hi', 'message_id': 'm1'}).encode()
    sig = hmac.new(b'test-only', raw, hashlib.sha256).hexdigest()
    result = client.post('/api/webhooks/whatsapp', data=raw, content_type='application/json',
                         headers={'X-Hub-Signature-256': 'sha256=' + sig})
    assert result.status_code == 200
    sending[0].assert_called_once()
    assert 'رد البوت' in caplog.text
    assert all(value not in caplog.text for value in (PHONE, 'private-reply', 'private-error'))


def test_gateway_failed_reply_warning_excludes_recipient_and_preview(
        client, fake_supabase, monkeypatch, caplog):
    import bot_agents
    import escalation
    from modules import messaging

    monkeypatch.setenv('WA_GATEWAY_SECRET', 'test-only')
    monkeypatch.setenv('WA_QUAL_ENABLED', '0')
    monkeypatch.setattr(messaging, '_wa_bot_enabled', lambda _account: True)
    monkeypatch.setattr(messaging, '_wa_is_customer', lambda _phone: True)
    monkeypatch.setattr(messaging, '_wa_lead_id', lambda _phone: 'L1')
    monkeypatch.setattr(messaging, '_wa_has_prior_chat', lambda *_: False)
    monkeypatch.setattr(escalation, 'acknowledge', Mock(return_value={}))
    monkeypatch.setattr(bot_agents, 'handle_incoming_message', Mock(return_value={'reply': 'private-reply'}))
    send = Mock(return_value={'ok': False, 'reason': 'private-error ' + PHONE})
    monkeypatch.setattr(messaging.wa_gateway, 'send_message', send)
    result = client.post('/api/wa/gateway/inbound', headers={'X-Gateway-Secret': 'test-only'},
                         json={'from': PHONE, 'chat_jid': PHONE + '@s.whatsapp.net',
                               'account_id': 'a1', 'direction': 'inbound', 'body': 'Hi'})
    assert result.status_code == 200 and result.json['data']['replied'] is False
    send.assert_called_once()
    assert 'رد البوت' in caplog.text
    assert all(value not in caplog.text for value in (PHONE, 'private-reply', 'private-error'))
    assert not any(row.get('direction') == 'outbound' for row in writes(fake_supabase, 'insert'))


def test_history_used_by_ai_and_training_omits_unconfirmed_outbound(
        client, admin_supabase, monkeypatch):
    import ai_client
    import ml_scoring

    history = [{'lead_id': 'L1', 'direction': 'outbound', 'wa_status': status, 'message_text': status or 'old'}
               for status in ('failed', 'skipped', 'unknown', 'sent', 'delivered', 'read', None)]
    history.append({'lead_id': 'L1', 'direction': 'inbound', 'message_text': 'Hi'})
    admin_supabase.set_table_default('whatsapp_messages', history)
    context = ai_client.gather_lead_context(admin_supabase, {'id': 'L1'})
    assert [m['message_text'] for m in context] == ['sent', 'delivered', 'read', 'old', 'Hi']
    admin_supabase.set_table_default('leads', [
        {**LEAD, 'id': 'L' + str(i), 'status': 'closed_won' if i % 2 else 'closed_lost'}
        for i in range(4)])
    features = Mock(wraps=ml_scoring.extract_features)
    monkeypatch.setattr(ml_scoring, 'extract_features', features)
    result = client.post('/api/admin/ml/train', headers=AUTH, json={'epochs': 2})
    assert result.status_code == 200
    assert [call.args[1:] for call in features.call_args_list if call.args[0]['id'] == 'L1'] == [(1, 4)]
