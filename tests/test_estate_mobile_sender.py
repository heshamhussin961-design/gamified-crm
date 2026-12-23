"""Entirely synthetic, including both push providers and both registration tables."""
import json
import sqlite3
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from scripts import estate_mobile_sender as sender

ORG = '00000000-0000-4000-8000-000000000001'
IOS = 'ExpoPushToken[synthetic-iphone]'
ANDROID = 'ExponentPushToken[synthetic-android]'
FCM = 'synthetic-firebase'


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv('PUBLIC_URL', 'https://al-saeb-crm.online')
    monkeypatch.setenv('DEFAULT_ORG_ID', ORG)
    monkeypatch.setenv('LOCAL_PG_DSN', 'synthetic')
    monkeypatch.setattr(sender.psycopg2, 'connect', MagicMock(side_effect=AssertionError('DB')))
    monkeypatch.setattr(sender.firebase, 'send_push', MagicMock(side_effect=AssertionError('send')))
    monkeypatch.setattr(sender.firebase, 'init_firebase', MagicMock(return_value=True))
    monkeypatch.setattr(sender.requests, 'post', MagicMock(side_effect=AssertionError('receipt')))
    monkeypatch.setattr(sender, 'POLL_DELAYS', (0, 0))


@pytest.mark.parametrize('with_org', [False, True])
def test_real_target_query_excludes_locked_other_org_and_conflicting_owners(with_org):
    # The target CTE uses portable SQL. Run it locally with named parameters.
    db = sqlite3.connect(':memory:')
    db.executescript("""
        ATTACH DATABASE ':memory:' AS public;
        CREATE TABLE public.employees (id,organization_id,is_active,is_locked);
        CREATE TABLE public.device_tokens(employee_id,organization_id,platform,token);
        CREATE TABLE public.push_subscriptions(employee_id,organization_id,platform,device_token);
        INSERT INTO public.employees VALUES ('a','our',1,0),('b','our',1,1),('c','our',0,0),
            ('d','other',1,0),('e','our',1,NULL),('f','our',1,0);
        INSERT INTO public.device_tokens VALUES ('a','our','ios','good-iphone'),
            ('a','our','android','conflicting-owner'),('a','our','android','conflicting-platform'),
            ('a','our','web','browser-only'),('a','other','ios','wrong-tenant'),
            ('d','other','ios','other-iphone'),('b','our','ios','locked-owner'),
            ('e','our','ios','unknown-lock');
        INSERT INTO public.push_subscriptions VALUES ('a','our','ios','good-iphone'),
            ('f','our','android','good-android'),('a','our','ios','conflicting-platform'),
            ('c','our','android','conflicting-owner'),('d','other','android','other-android'),
            ('a','our','web','browser-only');
    """)
    if with_org:
        db.execute("INSERT INTO public.push_subscriptions VALUES ('a','other','ios','wrong-org')")
    sql = sender.registration_query(with_org).replace('%(org)s', ':org')
    rows = db.execute(sql, {'org': 'our'}).fetchall()
    db.close()
    assert sorted(rows) == [('a', 'ios', 'good-iphone'), ('f', 'android', 'good-android')]


def use_database(monkeypatch, organizations=None):
    conn = MagicMock()
    cursor = MagicMock()
    pages = MagicMock()
    conn.cursor.side_effect = lambda name=None: pages if name else cursor
    cursor.__enter__.return_value = cursor
    pages.__enter__.return_value = pages
    cursor.fetchall.side_effect = [organizations or [(ORG,)], [('employee_id',), ('platform',),
                                                            ('device_token',), ('organization_id',)]]
    cursor.fetchone.return_value = (4,)
    pages.fetchmany.side_effect = [[('a', 'ios', IOS)], [('b', 'android', ANDROID),
                                   ('b', 'android', FCM), ('b', 'android', ANDROID)], []]
    monkeypatch.setattr(sender.psycopg2, 'connect', MagicMock(return_value=conn))
    return conn, cursor, pages


def report(capsys):
    capture = capsys.readouterr()
    assert not capture.err
    lines = capture.out.splitlines()
    assert len(lines) == 1 and lines[0].startswith('ESTATE_REPORT=')
    assert all(s not in lines[0] for s in [IOS, ANDROID, FCM, ORG, 'private-provider'])
    return json.loads(lines[0].split('=', 1)[1])


def test_preview_paginates_read_only_no_provider(monkeypatch, capsys):
    conn, cursor, pages = use_database(monkeypatch)
    assert sender.main(['maintenance', '--preview']) == 0
    result = report(capsys)
    assert result['preview'] and (result['staff'], result['linked'], result['devices']) == (4, 2, 3)
    assert result['platforms'] == {'ios': 1, 'android': 2}
    assert not result['attempted']
    assert pages.fetchmany.call_count == 3
    conn.set_session.assert_called_once_with(readonly=True, isolation_level='REPEATABLE READ')
    assert all(c.args[0].strip().lower().startswith('select') for c in cursor.execute.call_args_list)
    assert 'is_locked IS FALSE' in cursor.execute.call_args_list[-1].args[0]
    assert pages.execute.call_args.args[1] == {'org': ORG}
    sender.firebase.send_push.assert_not_called()
    sender.firebase.init_firebase.assert_not_called()
    sender.requests.post.assert_not_called()


@pytest.mark.parametrize('failure', ['wrong_site', 'another_org', 'db_failure', 'malformed_org'])
def test_unsent_is_only_a_presend_outcome(monkeypatch, capsys, failure):
    if failure == 'another_org':
        use_database(monkeypatch, [(ORG,), ('other',)])
    elif failure == 'wrong_site':
        monkeypatch.setenv('PUBLIC_URL', 'https://alsaeb-con.site')
    elif failure == 'malformed_org':
        monkeypatch.setenv('DEFAULT_ORG_ID', 'invalid')
    assert sender.main(['fault']) != 0
    assert capsys.readouterr().out.strip() == 'ESTATE_UNSENT'
    sender.firebase.send_push.assert_not_called()
    if failure in ('wrong_site', 'malformed_org'):
        sender.psycopg2.connect.assert_not_called()


def test_partial_results_explicit_receipts_and_no_resend(monkeypatch, capsys):
    use_database(monkeypatch)
    tickets = {IOS: 'first', ANDROID: 'second', FCM: 'third'}

    def push(device_token, title, body, data):
        print('private-provider')
        assert data == {'type': 'system_status'}
        assert 'CRM' in title and 'العقارات' in title and 'restored' in body.lower()
        return {'ok': True, 'message_id': tickets[device_token]}

    sender.firebase.send_push.side_effect = push
    values = [{'first': {'status': 'ok'}}, {'second': {'status': 'error', 'message': 'private-provider'}}]
    sender.requests.post.side_effect = [
        SimpleNamespace(status_code=200, json=lambda v=v: {'data': v}) for v in values
    ]
    assert sender.main(['restored']) == 0
    result = report(capsys)
    assert not result['preview'] and result['attempted'] == 3 and result['accepted'] == 2
    assert result['accepted_ios'] == result['accepted_android'] == 1
    assert result['accepted_staff'] == 2
    assert result['failed'] == 1 and not result['pending_receipts']
    assert sender.firebase.send_push.call_count == 3
    assert sender.requests.post.call_count == 2
    for call in sender.requests.post.call_args_list:
        assert call.args[0] == 'https://exp.host/--/api/v2/push/getReceipts'
        assert call.kwargs['timeout'] and call.kwargs['allow_redirects'] is False
    assert sender.requests.post.call_args.kwargs['json'] == {'ids': ['second']}


def test_receipt_exception_keeps_tickets_pending(monkeypatch, capsys):
    use_database(monkeypatch)

    def push(device_token, **kwargs):
        if device_token == FCM:
            raise TimeoutError('private-provider')
        return {'ok': True, 'message_id': 'first' if device_token == IOS else 'second'}

    sender.firebase.send_push.side_effect = push
    sender.requests.post.side_effect = TimeoutError('private-provider')
    assert sender.main(['maintenance']) == 0
    result = report(capsys)
    assert result['attempted'] == 3 and result['accepted'] == 0
    assert result['failed'] == result['unresolved'] == 1
    assert result['pending_receipts'] == 2


def test_expired_registrations_are_counted_without_removing_or_replaying(monkeypatch, capsys):
    use_database(monkeypatch)
    sender.firebase.send_push.side_effect = lambda device_token, **kwargs: (
        {'ok': True, 'message_id': 'first'} if device_token == IOS
        else {'ok': False, 'error': 'DeviceNotRegistered'})
    sender.requests.post.side_effect = [SimpleNamespace(status_code=200, json=lambda: {
        'data': {'first': {'status': 'error', 'details': {'error': 'DeviceNotRegistered'}}}})]
    assert sender.main(['maintenance']) == 0
    data = report(capsys)
    assert data['expired'] == data['failed'] == data['attempted'] == 3
    assert not data['accepted_staff']


def test_deadline_does_not_repeat_or_claim_unsent(monkeypatch, capsys):
    use_database(monkeypatch)
    gate = threading.Event()
    monkeypatch.setattr(sender, 'WORKERS', 1)
    monkeypatch.setattr(sender, 'SEND_SECONDS', .1)
    sender.firebase.send_push.side_effect = lambda **_: gate.wait(timeout=2)
    try:
        assert sender.main(['fault']) == 0
        result = report(capsys)
        assert result['attempted'] == result['unresolved'] == result['failed'] == 1
        assert result['skipped'] == 2
    finally:
        gate.set()


def test_missing_fcm_does_not_suppress_independent_expo(monkeypatch, capsys):
    use_database(monkeypatch)
    sender.firebase.init_firebase.return_value = False
    sender.firebase.send_push.side_effect = lambda **_: {'ok': False, 'error': 'private-provider'}
    assert sender.main(['fault']) == 0
    result = report(capsys)
    assert result['attempted'] == result['failed'] == 2
    assert result['skipped'] == 1
    sender.requests.post.assert_not_called()
