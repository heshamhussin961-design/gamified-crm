from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import app as server
import core
from push_i18n import inbox_english


def test_new_staff_session_is_saved_for_owner_and_push_opens_inbox(client, fake_supabase, monkeypatch):
    fake_supabase.set_rpc_response('touch_work_session', True)
    fake_supabase.set_table_default('employees', {'full_name': 'Sam'})
    fake_supabase.set_table_default('work_sessions', [{'id': 42}])
    fake_supabase.set_table_default('activity_feed', [])
    monkeypatch.setattr(server, '_owner_ids', lambda: ['owner'])
    with patch.object(server, 'send_push_to_employee') as send:
        server._log_activity('staff', 'GET', '/api/leads', 200, 20, None, 'test')
    events = [c['data'] for c in fake_supabase.calls() if c['op'] == 'insert'
              and isinstance(c.get('data'), dict) and c['data'].get('event_type')]
    assert len(events) == 1
    assert events[0]['employee_id'] == 'owner'
    assert events[0]['event_type'] == 'employee_signed_in'
    assert events[0]['metadata']['session_id'] == 42
    assert events[0]['is_public'] is False
    send.assert_called_once_with('owner', '🔵 دخول للنظام', 'Sam فتح النظام دلوقتي',
                                 url='/notifications', staff_presence=True)


@pytest.mark.parametrize('uid,status,new_session', [('owner', 200, True), ('staff', 403, True), ('staff', 200, False)])
def test_owner_denied_and_continuing_sessions_do_not_notify(client, fake_supabase, monkeypatch, uid, status, new_session):
    fake_supabase.set_rpc_response('touch_work_session', new_session)
    monkeypatch.setattr(server, '_owner_ids', lambda: ['owner'])
    with patch.object(server, '_presence_notice') as notice:
        server._log_activity(uid, 'GET', '/api/leads', status, 10, None, 'test')
    notice.assert_not_called()


def test_retry_does_not_replay_saved_session_notice(client, fake_supabase):
    fake_supabase.set_table_default('activity_feed', [{'id': 'saved'}])
    with patch.object(server, 'send_push_to_employee') as send:
        server._presence_notice('owner', 'employee_session_ended', 'End', 'Details', 'staff', 42)
    send.assert_not_called()
    assert not [c for c in fake_supabase.calls() if c['op'] == 'insert']


def test_activity_recipients_include_owner_and_cache_is_scoped(monkeypatch):
    query = MagicMock()
    query.select.return_value = query.in_.return_value = query.eq.return_value = query
    query.execute.side_effect = [SimpleNamespace(data=[{'id': 'owner-A'}]), SimpleNamespace(data=[{'id': 'owner-B'}])]
    monkeypatch.setattr(server, 'db', SimpleNamespace(table=lambda _: query))
    monkeypatch.setattr(server, '_admin_ids_cache', {})
    previous = core.get_tenant()
    try:
        core.set_tenant('company-A')
        assert server._notify_admin_ids() == ['owner-A']
        core.set_tenant('company-B')
        assert server._notify_admin_ids() == ['owner-B']
        core.set_tenant('company-A')
        assert server._notify_admin_ids() == ['owner-A']
        assert query.execute.call_count == 2
        query.in_.assert_called_with('role', ['admin', 'owner'])
    finally:
        core.set_tenant(previous)


def test_presence_preview_and_background_company_are_preserved(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('device_tokens', [{'token': 'synthetic', 'platform': 'ios'}])
    fake_supabase.set_table_default('push_subscriptions', [])
    monkeypatch.setattr(core, 'lang_of', lambda _: 'en')
    previous = core.get_tenant()
    try:
        core.set_tenant('company-A')
        with patch('threading.Thread') as thread, patch('firebase_client.send_push') as send:
            send.side_effect = lambda **kwargs: {'ok': core.get_tenant() == 'company-A'}
            core.send_push_to_employee('owner', '🔵 دخول للنظام', 'Sam فتح النظام دلوقتي',
                                       '/notifications', staff_presence=True)
            core.set_tenant('company-B')
            thread.call_args.kwargs['target']()
            assert core.get_tenant() == 'company-B'
        assert send.call_args.kwargs['body'] == 'Sam just opened the system'
        assert send.call_args.kwargs['title'] == '🔵 Signed in'
    finally:
        core.set_tenant(previous)


@pytest.mark.parametrize('status,deleted', [(403, False), (429, False), (500, False), (503, False), (None, False), (404, True), (410, True)])
def test_only_expired_web_push_subscriptions_are_removed(client, fake_supabase, monkeypatch, status, deleted):
    from pywebpush import WebPushException
    fake_supabase.set_table_default('device_tokens', [])
    fake_supabase.set_table_default('push_subscriptions', [{'id': 'browser', 'subscription': {'endpoint': 'https://example.invalid'}}])
    monkeypatch.setenv('VAPID_PRIVATE_KEY', 'synthetic')
    exc = WebPushException('synthetic failure', response=SimpleNamespace(status_code=status))
    with patch('threading.Thread') as thread, patch('pywebpush.webpush', side_effect=exc):
        core.send_push_to_employee('owner', 'Title', 'Body')
        thread.call_args.kwargs['target']()
    assert bool([c for c in fake_supabase.calls() if c['op'] == 'delete']) is deleted


def test_inbox_english_and_web_deep_link(client, fake_supabase):
    fake_supabase.set_table_default('activity_feed', [{'id': 'notice', 'title': '🔵 دخول للنظام', 'message': 'Sam فتح النظام دلوقتي'}])
    r = client.get('/api/my/notifications', headers={'Authorization': 'Bearer fake-token'})
    assert r.status_code == 200
    event = r.get_json()['data']['events'][0]
    assert event['title_en'] == '🔵 Signed in'
    assert event['message_en'] == 'Sam just opened the system'
    assert inbox_english('نص نظام غير معروف', 'Work update') == 'Work update'
    assert client.get('/notifications').location == '/app/notifications'
