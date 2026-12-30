"""One estate-only mobile notice, without starting the web app or background jobs.

ESTATE_UNSENT means no provider send was attempted. Once sending starts, a
partial report must never cause the caller to replay a whole batch.
"""
import argparse
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
import json
import logging
import os
import re
import threading
import time
import uuid

import psycopg2
import requests

import firebase_client as firebase


MESSAGES = {
    'maintenance': (
        'تحديث صيانة الصائب العقارات | CRM maintenance update',
        'الصيانة مستمرة. هنبلّغك هنا أول ما الخدمة ترجع.\n'
        'Maintenance is ongoing. We’ll notify you here when service resumes.',
    ),
    'fault': (
        'الصائب العقارات | CRM service update',
        'بعض الخدمات متأثرة بعطل.\nAn issue is affecting some services.',
    ),
    'restored': (
        'الصائب العقارات | CRM service update',
        'الخدمة متاحة من جديد.\nService has been restored.',
    ),
}
RECEIPTS = 'https://exp.host/--/api/v2/push/getReceipts'
WORKERS = 4
PAGE_SIZE = 250
SEND_SECONDS = 60
POLL_DELAYS = (2, 4)
POLL_SECONDS = 18
ACTIVE = 'organization_id = %(org)s AND is_active IS TRUE AND is_locked IS FALSE'
logger = logging.getLogger(__name__)


def registration_query(legacy_scoped):
    # Older installations scoped push_subscriptions by the employee FK only.
    # A token also registered to a different or locked owner is ambiguous.
    legacy_guard = 'AND p.organization_id = %(org)s' if legacy_scoped else ''
    return f"""
        WITH registrations AS (
            SELECT employee_id, platform, token FROM public.device_tokens
            WHERE organization_id = %(org)s AND platform IN ('ios','android')
            UNION ALL
            SELECT p.employee_id, p.platform, p.device_token FROM public.push_subscriptions p
            JOIN public.employees owner ON owner.id = p.employee_id
            WHERE owner.organization_id = %(org)s AND p.platform IN ('ios','android')
              {legacy_guard}
        ), consistent AS (
            SELECT token FROM registrations WHERE token IS NOT NULL
            GROUP BY token HAVING COUNT(DISTINCT employee_id) = 1
                AND COUNT(employee_id) = COUNT(*) AND COUNT(DISTINCT platform) = 1
        ), eligible AS (
            SELECT id FROM public.employees WHERE {ACTIVE}
        )
        SELECT DISTINCT r.employee_id, r.platform, r.token
        FROM registrations r JOIN consistent c ON c.token = r.token
        JOIN eligible e ON e.id = r.employee_id
        ORDER BY r.employee_id, r.platform, r.token
    """


def audience():
    if os.environ['PUBLIC_URL'].rstrip('/') != 'https://al-saeb-crm.online':
        raise ValueError('wrong installation')
    org = str(uuid.UUID(os.environ['DEFAULT_ORG_ID']))
    dsn = os.environ['LOCAL_PG_DSN'].strip()
    if not dsn:
        raise ValueError('missing local database')
    devices = {}
    with closing(psycopg2.connect(dsn, connect_timeout=5,
                                  options='-c statement_timeout=8000 -c lock_timeout=3000')) as conn:
        conn.set_session(readonly=True, isolation_level='REPEATABLE READ')
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM public.organizations LIMIT 2')
            if [str(row[0]) for row in cur.fetchall()] != [org]:
                raise ValueError('ambiguous tenant')
            cur.execute("SELECT set_config('app.organization_id', %s, true)", (org,))
            cur.execute("""SELECT column_name FROM information_schema.columns
                           WHERE table_schema='public' AND table_name='push_subscriptions'""")
            columns = {name for name, in cur.fetchall()}
            if not {'employee_id', 'platform', 'device_token'} <= columns:
                raise ValueError('unknown registration schema')
            cur.execute('SELECT COUNT(*) FROM public.employees WHERE ' + ACTIVE, {'org': org})
            staff = cur.fetchone()[0]
        with conn.cursor(name='estate_mobile_registrations') as pages:
            pages.execute(registration_query('organization_id' in columns), {'org': org})
            while rows := pages.fetchmany(PAGE_SIZE):
                for owner, platform, token in rows:
                    if (not owner or platform not in ('ios', 'android') or not isinstance(token, str)
                            or not re.fullmatch(r'\S{10,4096}', token)):
                        continue
                    if devices.setdefault(token, (owner, platform)) != (owner, platform):
                        raise ValueError('ambiguous mobile registration')
    linked = len({owner for owner, _ in devices.values()})
    if linked > staff:
        raise ValueError('invalid staff coverage')
    return staff, linked, devices


def summarize(staff, linked, devices, preview):
    counts = Counter(platform for _, platform in devices.values())
    return dict(preview=preview, staff=staff, linked=linked, devices=len(devices),
                platforms={p: counts[p] for p in ('ios', 'android')},
                attempted=0, accepted=0, failed=0, pending_receipts=0, skipped=0,
                accepted_ios=0, accepted_android=0, unresolved=0, accepted_staff=0, expired=0)


def send_one(token, title, body):
    try:
        result = firebase.send_push(device_token=token, title=title, body=body,
                                    data={'type': 'system_status'})
        if not result.get('ok'):
            if result.get('unregistered') or result.get('error') == 'DeviceNotRegistered':
                return 'expired', None
            return 'failed', None
        ticket = result.get('message_id')
        if not isinstance(ticket, str) or not ticket.strip():
            return 'unresolved', None
        return ('ticket' if firebase.is_expo_token(token) else 'accepted'), ticket
    except Exception:
        logger.warning('Mobile send outcome unavailable')
        return 'unresolved', None


def poll_receipts(tickets):
    """Check Expo's provider handoff. Never repeat an original notification."""
    outstanding = set(tickets)
    states = {}
    deadline = time.monotonic() + POLL_SECONDS
    for delay in POLL_DELAYS:
        if not outstanding or time.monotonic() + delay >= deadline:
            break
        time.sleep(delay)
        ids = sorted(outstanding)
        for start in range(0, len(ids), 100):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return states
            batch = ids[start:start + 100]
            try:
                response = requests.post(RECEIPTS, json={'ids': batch},
                                         timeout=min(4, remaining), allow_redirects=False)
                if response.status_code != 200:
                    continue
                data = response.json().get('data')
                for ticket in batch:
                    status = (data.get(ticket) or {}).get('status')
                    if status in ('ok', 'error'):
                        states[ticket] = 'accepted' if status == 'ok' else 'failed'
                        if status == 'error' and (data[ticket].get('details') or {}).get('error') == 'DeviceNotRegistered':
                            states[ticket] = 'expired'
                        outstanding.discard(ticket)
            except Exception:
                logger.warning('Expo receipts unavailable')
    return states


def dispatch(mode, devices, report):
    # SDK calls can outlive the host timer. Stop claiming new devices at the
    # deadline and label every in-flight attempt unresolved instead of retrying.
    has_fcm = any(not firebase.is_expo_token(token) for token in devices)
    configured = not has_fcm or firebase.init_firebase()
    targets = [t for t in devices if configured or firebase.is_expo_token(t)]
    if devices and not targets:
        raise ValueError('no configured mobile provider')
    queue = iter(targets)
    lock = threading.Lock()
    stopped = threading.Event()
    deadline = time.monotonic() + SEND_SECONDS
    outcomes = {}

    def worker():
        while True:
            with lock:
                if stopped.is_set() or time.monotonic() >= deadline:
                    return
                token = next(queue, None)
                if token is None:
                    return
                report['attempted'] += 1
                outcomes[token] = ('unresolved', None)
            result = send_one(token, *MESSAGES[mode])
            with lock:
                if not stopped.is_set():
                    outcomes[token] = result

    workers = [threading.Thread(target=worker, daemon=True) for _ in range(min(WORKERS, len(targets)))]
    try:
        for thread in workers:
            thread.start()
        for thread in workers:
            thread.join(timeout=max(0, deadline - time.monotonic()))
    finally:
        with lock:
            stopped.set()
    tickets = Counter(ticket for status, ticket in outcomes.values() if status == 'ticket')
    receipts = poll_receipts(tickets)
    covered = set()
    for token, (status, ticket) in outcomes.items():
        if status == 'ticket':
            status = receipts.get(ticket, 'pending') if tickets[ticket] == 1 else 'unresolved'
        if status == 'accepted':
            report['accepted'] += 1
            owner, platform = devices[token]
            covered.add(owner)
            report['accepted_' + platform] += 1
        elif status == 'pending':
            report['pending_receipts'] += 1
        else:
            report['failed'] += 1
            report['expired'] += int(status == 'expired')
            report['unresolved'] += int(status == 'unresolved')
    report['accepted_staff'] = len(covered)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=MESSAGES)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    report = None
    # Provider libraries can log registration details. The host consumes one
    # aggregate line only, even on a partial response or a configuration error.
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            staff, linked, devices = audience()
            report = summarize(staff, linked, devices, args.preview)
            if not args.preview:
                dispatch(args.mode, devices, report)
    except Exception:
        logger.warning('Estate notification batch did not finish normally')
        if not report or not report['attempted']:
            print('ESTATE_UNSENT')
            return 2
        missing = report['attempted'] - report['accepted'] - report['pending_receipts'] - report['failed']
        report['failed'] += missing
        report['unresolved'] += missing
    finally:
        logging.disable(previous)
    if not args.preview:
        report['skipped'] = report['devices'] - report['attempted']
    print('ESTATE_REPORT=' + json.dumps(report, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
