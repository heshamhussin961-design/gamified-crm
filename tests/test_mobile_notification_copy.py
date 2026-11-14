from unittest.mock import patch

import pytest
from flask import request

import app as server
import core
from push_i18n import mobile_preview


@pytest.mark.parametrize('path', ['/api/me/push-token', '/api/me/push-test'])
@pytest.mark.parametrize('method', ['POST', 'DELETE'])
def test_device_maintenance_does_not_create_staff_activity_or_presence(client, path, method):
    with server.app.test_request_context(path, method=method):
        request.user_id = 'synthetic-staff'
        response = server.app.response_class(status=200)
        with patch.object(server, '_notify_actor') as actor, \
                patch.object(server, '_queue_notify_action') as queue, \
                patch('threading.Thread') as thread, \
                patch.dict(server.app.config, TESTING=False):
            assert server._admin_action_notify(response) is response
            assert server._activity_record(response) is response
        actor.assert_not_called()
        queue.assert_not_called()
        thread.assert_not_called()


@pytest.mark.parametrize('path', ['/api/leads/synthetic/status', '/api/leads/synthetic/notes', '/api/actions/call'])
def test_real_staff_work_still_notifies(client, path):
    with server.app.test_request_context(path, method='POST'):
        request.user_id = 'synthetic-staff'
        response = server.app.response_class(status=200)
        with patch.object(server, '_notify_actor', return_value=('sales_agent', 'Sam')), \
                patch.object(server, '_queue_notify_action') as queue:
            server._admin_action_notify(response)
        queue.assert_called_once_with('synthetic-staff', 'Sam', 'POST', path)


@pytest.mark.parametrize('lang', ['ar', 'en'])
def test_different_event_types_have_different_private_previews(lang):
    previews = [mobile_preview(title, 'Secret customer +97100000000', lang)
                for title in ['📋 ليد جديد', '🐕 متابعة مطلوبة', '📊 التقرير الأسبوعي جاهز']]
    assert len(set(previews)) == 3
    assert all('Secret' not in str(p) and '+971' not in str(p) for p in previews)


@pytest.mark.parametrize('lang,expected', [
    ('ar', ('تغيير حالة ليد', 'Sam: غيّر حالة ليد')),
    ('en', ('Lead status changed', 'Sam: changed a lead status')),
])
def test_staff_preview_names_employee_and_action(lang, expected):
    assert mobile_preview('🔔 نشاط موظف', 'Sam: غيّر حالة ليد', lang, staff_activity=True) == expected


def test_unknown_staff_copy_does_not_expose_api_paths_or_free_text():
    title, body = mobile_preview('🔔 نشاط موظف', 'Sam: أضاف (secret/customer)', 'en', staff_activity=True)
    assert title == 'Employee activity'
    assert 'secret' not in body and 'customer' not in body
    assert mobile_preview('Private customer', 'Secret phone', 'en')[0] == 'Al Saeb'


def test_real_staff_action_push_uses_safe_preview_and_inbox_link(client, fake_supabase, monkeypatch):
    monkeypatch.setattr(server, '_notify_admin_ids', lambda: ['owner'])
    monkeypatch.setattr(server, '_admin_push_throttle', {})
    with patch.object(server, 'send_push_to_employee') as send:
        server._notify_admins_action('staff', 'Sam', 'POST', '/api/actions/call')
    send.assert_called_once_with('owner', '🔔 نشاط موظف', 'Sam: سجّل مكالمة',
                                 '/notifications', staff_activity=True)


def test_native_sender_distinguishes_events_without_unmasking_customer(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('device_tokens', [{'token': 'synthetic', 'platform': 'ios'}])
    fake_supabase.set_table_default('push_subscriptions', [])
    monkeypatch.setattr(core, 'lang_of', lambda _: 'en')
    with patch('threading.Thread') as thread, patch('firebase_client.send_push', return_value={'ok': True}) as send:
        core.send_push_to_employee('staff', '📋 ليد جديد', 'اتعين ليك: Private customer')
        thread.call_args.kwargs['target']()
    assert send.call_args.kwargs['title'] == '📋 New lead'
    assert 'Private customer' not in send.call_args.kwargs['body']
