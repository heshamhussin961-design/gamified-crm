"""Estate host timer. Observe service state even while the web container is stopped."""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from pathlib import Path

PUBLIC = 'https://al-saeb-crm.online'
MONITOR = Path('/home/ubuntu/uploads/.monitor_state.json')
STATE = Path('/var/lib/saeb-estate-mobile/state.json')


class Unsent(Exception):
    """The sender explicitly confirmed that no delivery was attempted."""


def read_json(url):
    try:
        response = urllib.request.urlopen(url, timeout=8)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        if response.geturl() != url:
            raise ValueError('Unexpected redirect')
        payload = json.loads(response.read(65536))
        if not isinstance(payload, dict):
            raise ValueError('Invalid status response')
        return response.status, payload


def probe():
    try:
        status, public = read_json(PUBLIC + '/api/config')
        if status == 503 and public.get('code') == 'maintenance':
            return 'maintenance'
        if status == 200 and public.get('supabase_url'):
            status, body = read_json('http://127.0.0.1:5000/api/health/deep')
            if status == 200 and body.get('status') == 'ok' and body.get('db') == 'up':
                return 'healthy'
    except (ValueError, OSError, HTTPException) as exc:
        print('Estate health unavailable', type(exc).__name__)
    return 'fault'


def issues(path, now):
    """Unknown/stale readings must never clear an open incident."""
    try:
        if path.is_symlink() or not 0 <= now - path.stat().st_mtime <= 1800:
            return None
        data = json.loads(path.read_text(encoding='utf-8'))
        checks = data.get('observations') if isinstance(data, dict) else None
        if isinstance(checks, dict) and checks and all(type(v) is bool for v in checks.values()):
            return sorted(key for key, value in checks.items() if not value)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        print('Estate monitor unavailable', type(exc).__name__)
    return None


def deliver(event):
    if event not in ('maintenance', 'fault', 'restored'):
        raise ValueError('Invalid event')
    cmd = ['docker', 'compose', 'run', '--rm', '--no-deps', '-T', '-w', '/app',
           '-e', 'PUBLIC_URL=' + PUBLIC, '--entrypoint', 'python', 'app',
           '-m', 'scripts.estate_mobile_sender', event]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=155)
    output = result.stdout.strip()
    if result.returncode == 2 and output == 'ESTATE_UNSENT':
        raise Unsent('Mobile delivery unavailable before sending')
    if result.returncode or not output.startswith('ESTATE_REPORT='):
        raise RuntimeError('Unconfirmed mobile delivery')
    report = json.loads(output.removeprefix('ESTATE_REPORT='))
    if report.get('preview') is not False or type(report.get('accepted')) is not int:
        raise RuntimeError('Invalid delivery report')
    return report


def save(path, value):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as out:
        json.dump(value, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)


def tick(path, observed, broken, send):
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    state = previous.copy()
    current = previous.get('availability', 'healthy')
    event = None
    if current != observed:
        # Explicit maintenance is authoritative. Otherwise require two samples.
        if observed != 'maintenance' and previous.get('candidate') != observed:
            save(path, {**previous, 'candidate': observed})
            return
        state['availability'] = observed
        event = 'restored' if observed == 'healthy' else observed
        state['issues'] = []
    state.pop('candidate', None)
    if observed == 'healthy' and broken is not None and not event:
        before = set(state.get('issues', []))
        if set(broken) - before:
            event = 'fault'
        elif before and not broken:
            event = 'restored'
        state['issues'] = broken
    if event:
        # Record the transition before provider I/O. Never repeat a partial or
        # ambiguous send, even after an interrupted process or power failure.
        state.update(event=event, timestamp=int(time.time()), report={'unconfirmed': True})
        save(path, state)
        try:
            state['report'] = send(event)
        except Unsent:
            save(path, previous)
            raise
        print(event, json.dumps(state['report'], sort_keys=True))
    if state != previous:
        save(path, state)


if __name__ == '__main__':
    import fcntl  # Linux host only
    if Path.cwd() != Path('/root/gamified-crm') or not STATE.parent.is_dir():
        raise SystemExit('Expected estate host and systemd state directory')
    with STATE.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tick(STATE, probe(), issues(MONITOR, time.time()), deliver)
