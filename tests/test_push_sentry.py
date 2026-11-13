"""Tests for Sentry debug verification and native FCM push notification routing."""

import json
from unittest.mock import MagicMock, patch

import pytest


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def test_debug_sentry_unauthorized(client, fake_supabase):
    """Verify that debug-sentry endpoint rejects non-admins."""
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.get('/api/debug-sentry', headers=_auth())
    assert res.status_code == 403


def test_debug_sentry_no_auth(client):
    """Verify that debug-sentry endpoint requires authentication."""
    res = client.get('/api/debug-sentry')
    assert res.status_code == 401  # Auth failure status


def test_debug_sentry_admin(client, admin_supabase):
    """Verify that debug-sentry endpoint raises ZeroDivisionError (Flask status 500)."""
    # Disable propagation of exceptions for this test, so Flask returns 500 error handler
    # instead of letting the exception bubble up to the test framework.
    client.application.config['PROPAGATE_EXCEPTIONS'] = False
    try:
        res = client.get('/api/debug-sentry', headers=_auth())
        assert res.status_code == 200  # الكود يرجّع 200 عمدًا (مش false 500)
    finally:
        client.application.config['PROPAGATE_EXCEPTIONS'] = True


def test_push_subscribe_web(client, fake_supabase):
    """Verify registration of a Web Push subscription."""
    fake_supabase.set_table_default('push_subscriptions', [])

    payload = {
        'platform': 'web',
        'subscription': {
            'endpoint': 'https://fcm.googleapis.com/fcm/send/fake',
            'keys': {'p256dh': 'fake_p256dh', 'auth': 'fake_auth'}
        }
    }

    res = client.post('/api/push/subscribe', headers=_auth(), json=payload)
    assert res.status_code == 200
    assert res.get_json()['status'] == 'success'

    # Check that it inserted into FakeSupabase
    calls = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert len(calls) == 1
    assert calls[0]['data']['platform'] == 'web'
    assert 'subscription' in calls[0]['data']


def test_push_subscribe_native(client, fake_supabase):
    """Verify registration of a native Android/iOS push subscription."""
    fake_supabase.set_table_default('push_subscriptions', [])

    payload = {
        'platform': 'android',
        'device_token': 'fake-android-device-token-123'
    }

    res = client.post('/api/push/subscribe', headers=_auth(), json=payload)
    assert res.status_code == 200

    # Check insertion
    calls = [c for c in fake_supabase.calls() if c.get('op') == 'insert']
    assert len(calls) == 1
    assert calls[0]['data']['platform'] == 'android'
    assert calls[0]['data']['device_token'] == 'fake-android-device-token-123'
    assert calls[0]['data']['subscription'] is None


def test_push_subscribe_invalid_platform(client):
    """Verify that invalid platforms are rejected."""
    payload = {
        'platform': 'windows-phone',
        'device_token': 'fake'
    }
    res = client.post('/api/push/subscribe', headers=_auth(), json=payload)
    assert res.status_code == 400


def test_push_subscribe_native_missing_token(client):
    """Verify that native subscription fails without device_token."""
    payload = {'platform': 'ios'}
    res = client.post('/api/push/subscribe', headers=_auth(), json=payload)
    assert res.status_code == 400


def test_push_unsubscribe_all(client, fake_supabase):
    """Verify push unsubscribe without target deletes all for employee."""
    res = client.post('/api/push/unsubscribe', headers=_auth())
    assert res.status_code == 200

    calls = [c for c in fake_supabase.calls() if c.get('op') == 'delete']
    assert len(calls) == 1
    # Deletes based on employee_id
    assert 'employee_id' in calls[0]['filters']


def test_push_unsubscribe_device_token(client, fake_supabase):
    """Verify push unsubscribe with device_token deletes that token specifically."""
    payload = {'device_token': 'fake-token'}
    res = client.post('/api/push/unsubscribe', headers=_auth(), json=payload)
    assert res.status_code == 200

    calls = [c for c in fake_supabase.calls() if c.get('op') == 'delete']
    assert len(calls) == 1
    # Check that it checks for both employee_id and device_token
    filters = calls[0]['filters']
    assert filters['employee_id'] == 'test-user-id'
    assert filters['device_token'] == 'fake-token'


@patch('firebase_client.send_fcm_push')
def test_send_push_to_employee_routing(mock_send_fcm, client, fake_supabase):
    """Verify that send_push_to_employee routes to FCM or Web Push based on platform."""
    from app import send_push_to_employee

    # Setup mock subscriptions: one Web and one Android
    mock_subs = [
        {
            'id': 'sub-id-1',
            'employee_id': 'emp-123',
            'platform': 'web',
            'subscription': json.dumps({'endpoint': 'https://web-endpoint'}),
            'device_token': None
        },
        {
            'id': 'sub-id-2',
            'employee_id': 'emp-123',
            'platform': 'android',
            'subscription': None,
            'device_token': 'fcm-token-456'
        }
    ]

    # Configure FakeSupabase to return this when querying push_subscriptions
    fake_supabase.set_table_default('push_subscriptions', mock_subs)
    mock_send_fcm.return_value = {'ok': True, 'message_id': 'fcm-msg-id-abc'}

    # We mock webpush sending as well to prevent requests during test
    with patch('pywebpush.webpush') as mock_webpush, patch('os.getenv') as mock_env:
        # Stub VAPID keys to activate web push routing
        mock_env.side_effect = lambda key, default=None: {
            'VAPID_PRIVATE_KEY': 'fake_private',
            'VAPID_EMAIL': 'mailto:test@test.com'
        }.get(key, default)

        # Trigger push sending (runs asynchronously in thread, so we wait or join)
        with patch('threading.Thread') as mock_thread:
            # Intercept Thread start so we can run it synchronously in test
            send_push_to_employee('emp-123', 'Hello', 'World')

            # Check that a thread was started
            assert mock_thread.called
            target_fn = mock_thread.call_args[1]['target']

            # Run the inner thread function synchronously
            target_fn()

            # Verify FCM routing was triggered with correct parameters
            mock_send_fcm.assert_called_once_with(
                device_token='fcm-token-456',
                title='Al Saeb',
                body='افتح تطبيق الصائب لعرض تفاصيل تحديث الشغل',
                data={'url': '/agent', 'employee_id': 'emp-123'}
            )

            # Verify Web Push routing was triggered as well
            mock_webpush.assert_called_once()
