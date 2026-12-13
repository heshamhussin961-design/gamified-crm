"""Server-only Salma refresh supervisor. No desktop dependency or source API purchase."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import uuid
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

ORG = '00000000-0000-0000-0000-000000000001'
ROOT = Path('/srv/saeb-browser')
CODE = ROOT / 'code/tools/server_sources'
STATE = Path('/var/lib/saeb-source-refresh')
SOURCES = ('dari', 'dxbinteract', 'reelly')
RESERVE = 8 * 1024 ** 3


def now():
    return datetime.now(timezone.utc)


def save(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding='utf8')
    temp.replace(path)


def due(source, state, instant):
    if state.get('enabled') is False:
        return False
    local = instant.astimezone(ZoneInfo('Asia/Dubai'))
    if source != 'reelly' and local.hour < 9:
        return False
    attempt = state.get('last_attempt')
    if state.get('reason') == 'storage_low' and attempt:
        # Only local capacity recovery is retryable. Access warnings retain
        # their daily stop; all per-phase disk guards still run unchanged.
        return (instant - datetime.fromisoformat(attempt) >= timedelta(minutes=30)
                and shutil.disk_usage('/').free >= RESERVE + 300 * 1024 ** 2)
    if source == 'reelly':
        # Anchor the daily cadence to the start, so a long archive review does
        # not push tomorrow's start back by its whole duration. The run lock
        # still prevents overlapping cycles, and failed access waits 24 hours.
        previous = attempt or state.get('last_success')
        return not previous or instant - datetime.fromisoformat(previous) >= timedelta(hours=24)
    # A broken session/layout is reported, not hammered every fifteen minutes.
    if attempt and datetime.fromisoformat(attempt).astimezone(ZoneInfo('Asia/Dubai')).date() == local.date():
        return False
    success = state.get('last_success')
    if not success:
        return True
    previous = datetime.fromisoformat(success)
    return previous.astimezone(ZoneInfo('Asia/Dubai')).date() < local.date()


def public_state(state):
    return {'enabled': True, 'executor': 'server', 'agent': 'salma',
            'timezone': 'Asia/Dubai', 'market_time': '09:00', 'offplan_interval_days': 1,
            'offplan_interval_hours': 24,
            'sources': {key: {k: v for k, v in value.items() if k in
                        ('enabled', 'status', 'last_attempt', 'last_success', 'finished_at', 'reason', 'receipt', 'warnings')}
                        for key, value in state.items() if key in SOURCES}}


def publish(state):
    # stdin contains only scoped status JSON, never a credential or shell code.
    program = """import json,sys
from app import app
import core
with app.app_context():
 core.set_tenant('00000000-0000-0000-0000-000000000001')
 core.set_setting('source_refresh_server:00000000-0000-0000-0000-000000000001',json.loads(sys.stdin.read()))
"""
    subprocess.run(['docker', 'exec', '-i', 'alsaeb-crm', 'python', '-c', program],
                   input=json.dumps(public_state(state)), text=True, check=True,
                   stdout=subprocess.DEVNULL, timeout=60)


def command(args, log, timeout, input_path=None):
    with ExitStack() as stack:
        stream = stack.enter_context(log.open('ab'))
        source = stack.enter_context(Path(input_path).open('rb')) if input_path else None
        process = subprocess.Popen(args, stdin=source, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                print('Timed-out collector did not exit after TERM; stopping its process group', flush=True)
                os.killpg(process.pid, signal.SIGKILL); process.wait()
            raise RuntimeError('step_timeout') from exc
    if code:
        # Detailed output stays in the private server log; UI gets an actionable code.
        content = log.read_text(errors='replace')[-6000:]
        raise RuntimeError(failure_reason(content))


def failure_reason(content):
    reasons = ('storage_low', 'source_access_warning', 'reelly_owner_login',
               'reelly_source_access_paused', 'dubai_owner_login_required',
               'dubai_source_layout_changed', 'dari_export_count_mismatch')
    for line in reversed(content.splitlines()):
        values = []
        try:
            value = json.loads(line)
        except ValueError:
            logger.debug('Collector line is not JSON; checking textual failure markers')
            value = None
        if isinstance(value, dict):
            if value.get('storage_low') is True:
                return 'storage_low'
            if value.get('source_stop') is True:
                return 'source_access_warning'
            values = [value.get(k) for k in ('error', 'reason')]
        elif match := re.match(r'^(?:[\w.]*Error|[\w.]*Exception|[\w.]*SourceUnavailable):\s*(.+)$', line):
            values = [match[1]]
        for value in values:
            if isinstance(value, str):
                if re.fullmatch(r'reelly_full_catalog_key_required|reelly_clients_[a-z_]+',value):
                    return value
                if value in ('source_http_401', 'source_http_403', 'source_http_429'):
                    return 'source_access_warning'
                if reason := next((r for r in reasons if r in value), None):
                    return reason
    # Progress records routinely contain "storage_low": false. Their field
    # names are not evidence of a disk or source warning.
    return 'source_step_failed'


def app_command(script, *args, seconds=600, stdin=False):
    # The in-container timeout stops the actual worker too, not just docker exec.
    return ['docker', 'exec', *(['-i'] if stdin else []), 'alsaeb-crm', 'timeout', '-s', 'TERM', '-k', '30',
            str(seconds), 'python', script, *args]


def capture_path(record, source):
    current = record.get('capture')
    if current:
        path = Path(current).resolve()
        if path.parent != ROOT / 'captures' or not re.fullmatch(re.escape(source)+r'-[0-9TZ-]+', path.name):
            raise ValueError('Invalid stored capture path')
        return path
    return ROOT / 'captures' / (source + '-' + now().strftime('%Y%m%dT%H%M%SZ'))


def prepare_attempt(source, record):
    # Persist these before starting a child process: a machine/service restart
    # must resume the same capture and import identity, not start a second job.
    record['capture'] = str(capture_path(record, source))
    if source == 'reelly':
        record.setdefault('run_id', str(uuid.uuid4()))
    record.update(status='running', last_attempt=now().isoformat(), reason=None)


def capture_files(capture):
    files = list(capture.rglob('*'))
    if len(files) > 20000 or any(p.is_symlink() for p in files):
        raise ValueError('Unexpected capture tree')
    if any(p.is_file() and (p.suffix not in ('.json', '.csv') or p.stat().st_size > 50 * 1024**2) for p in files):
        raise ValueError('Unexpected capture file')
    return files


def catalogue_chunks(capture):
    """Keep immutable receipts on disk; only one project is in transit at once."""
    capture_files(capture)
    header = {'index': json.loads((capture/'index.json').read_text(encoding='utf8')),
              'status': json.loads((capture/'status.json').read_text(encoding='utf8'))}
    def encoded(value):
        raw = (json.dumps(value, ensure_ascii=False)+'\n').encode('utf8')
        if len(raw) > 50 * 1024**2:
            raise ValueError('Unexpected capture file size')
        if shutil.disk_usage('/').free < RESERVE + len(raw)*12:
            raise RuntimeError('storage_low')
        return raw
    yield encoded(header)
    for path in sorted((capture/'projects').glob('*.json')):
        yield encoded(json.loads(path.read_text(encoding='utf8')))


def stream_catalogue(capture, run_id, log):
    args = app_command('tools/import_reelly_catalog.py', '--stream', '--organization', ORG,
                       '--run-id', run_id, '--executor', 'server', seconds=1740, stdin=True)
    with log.open('ab') as output:
        process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=output,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        try:
            for chunk in catalogue_chunks(capture):
                process.stdin.write(chunk)
                process.stdin.flush()
            process.stdin.close()
            code = process.wait(timeout=1800)
            if code:
                raise RuntimeError(failure_reason(log.read_text(errors='replace')[-6000:]))
        except BrokenPipeError as exc:
            raise RuntimeError(failure_reason(log.read_text(errors='replace')[-6000:])) from exc
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    logger.warning('Stopping timed-out catalogue stream process group')
                    os.killpg(process.pid, signal.SIGKILL); process.wait()


def copy_into_app(capture):
    files = capture_files(capture)
    size = sum(p.stat().st_size for p in files if p.is_file())
    if shutil.disk_usage('/').free < RESERVE + size * 12:
        raise RuntimeError('storage_low')
    target = '/tmp/saeb-source-refresh/' + capture.name
    subprocess.run(['docker', 'exec', 'alsaeb-crm', 'mkdir', '-p', target], check=True, timeout=30)
    subprocess.run(['docker', 'cp', str(capture) + '/.', 'alsaeb-crm:' + target], check=True, timeout=180)
    # docker cp creates root-owned files, while the CRM intentionally runs as
    # an unprivileged user. Keep captures private and assign only this bounded
    # temporary copy to the actual container identity.
    identity = json.loads(subprocess.check_output(
        ['docker', 'exec', 'alsaeb-crm', 'python', '-c',
         'import json,os;print(json.dumps([os.getuid(),os.getgid()]))'], timeout=30))
    if len(identity) != 2 or any(type(v) is not int or v < 1 for v in identity):
        raise ValueError('CRM must run with an unprivileged identity')
    ownership = """import os,pathlib,sys
p=pathlib.Path(sys.argv[1])
assert p.parent==pathlib.Path('/tmp/saeb-source-refresh') and not p.is_symlink()
files=[p,*p.rglob('*')]
assert all(not f.is_symlink() and (f.is_file() or f.is_dir()) for f in files)
for f in files:
 os.chown(f,int(sys.argv[2]),int(sys.argv[3]))
 f.chmod(0o700 if f.is_dir() else 0o600)
"""
    subprocess.run(['docker', 'exec', '-u', '0', 'alsaeb-crm', 'python', '-c',
                    ownership, target, *map(str, identity)], check=True, timeout=60)
    return target


def remove_app_copy(target):
    program = """import pathlib,shutil,sys
p=pathlib.Path(sys.argv[1]).resolve()
assert p.parent==pathlib.Path('/tmp/saeb-source-refresh') and p.name
shutil.rmtree(p)
"""
    subprocess.run(['docker', 'exec', 'alsaeb-crm', 'python', '-c', program, target], check=True, timeout=60)


def import_coverage(log):
    """An exited importer is not proof that every source section was available."""
    for line in reversed(log.read_text(encoding='utf8').splitlines()):
        try:
            value = json.loads(line)
        except ValueError:
            logger.debug('Skipping non-JSON collector line while locating the import receipt')
            continue
        if not isinstance(value, dict) or not {'complete', 'collected', 'imported', 'incomplete', 'missing'} <= value.keys():
            continue
        if value.get('failed') or value.get('missing') or value.get('country_unverified') or value.get('source_stopped'):
            raise RuntimeError('reelly_import_incomplete')
        gaps = value['incomplete']
        if not isinstance(gaps, list) or (value['complete'] is not True and not gaps):
            raise RuntimeError('reelly_import_incomplete')
        return {'source_complete': value['complete'] is True, 'source_sections_missing': len(gaps),
                'imported': value['imported'], 'collected': value['collected']}
    raise RuntimeError('reelly_import_receipt_missing')


def refresh(source, record, logs):
    if source == 'reelly' and (STATE/'reelly-clients.enabled').is_file():
        # One scheduler and the same disk/locking guards for both transports.
        log = logs/'clients-api.log'
        command(app_command('-m','tools.server_sources.reelly_clients',seconds=6*3600-60),log,6*3600)
        receipt = json.loads(log.read_text(encoding='utf8').splitlines()[-1])
        count = receipt['source_count']
        if not count or (receipt['imported'],receipt['collected'],receipt['distinct_projects'])!=(count,count,count):
            raise RuntimeError('reelly_clients_db_verification')
        record.update(receipt=receipt,warnings=[])
        return
    capture = capture_path(record, source)
    record['capture'] = str(capture)
    captured = capture / ('capture-receipt.json' if source == 'reelly' else 'manifest.json')
    # Resume a fully captured source at import, or a partial Reelly tree at its
    # unfinished projects. Never reset an unknown paid translation attempt.
    if not captured.is_file():
        args = ['runuser', '-u', 'saeb-browser', '--', str(ROOT / 'venv/bin/python'),
                str(CODE / ('reelly.py' if source == 'reelly' else 'market.py')), '--output', str(capture)]
        if source != 'reelly':
            args += ['--source', source]
        command(args, logs / 'capture.log', 6 * 3600 if source == 'reelly' else 1200)
    target = copy_into_app(capture) if source != 'reelly' else None
    try:
        if source != 'reelly':
            options = ['--manifest', target + '/manifest.json', '--organization', ORG]
            command(app_command('tools/refresh_market_data.py', *options, seconds=120), logs / 'validate.log', 180)
            command(app_command('tools/refresh_market_data.py', *options, '--apply', seconds=540), logs / 'import.log', 600)
            receipt = json.loads(captured.read_text())['sources'][0]
            record['receipt'] = {k: receipt[k] for k in ('source_total', 'coverage', 'captured_at', 'sha256')}
        else:
            run_id = record.setdefault('run_id', str(uuid.uuid4()))
            stream_catalogue(capture, run_id, logs / 'import.log')
            record['receipt'] = json.loads(captured.read_text())
            coverage = import_coverage(logs / 'import.log')
            record['receipt'].update(coverage)
            record['warnings'] = [] if coverage['source_complete'] else ['source:incomplete_sections']
            # Metadata only; existing durable cumulative USD20 ledger, no POST
            # retry and no PDF/HTML brochure/OCR pipeline flags.
            for phase, args, limit in (
                ('assets', ['--organization', ORG, '--limit', '100000', '--workers', '3'], 8 * 3600),
                ('translation', ['--organization', ORG, '--limit', '10000'], 3 * 3600),
            ):
                script = 'tools/archive_offplan_assets.py' if phase == 'assets' else 'tools/translate_offplan_catalog.py'
                try:
                    command(app_command(script, *args, seconds=limit-60), logs / (phase + '.log'), limit)
                except RuntimeError as exc:
                    record['warnings'].append(phase + ':' + str(exc))
                    print(json.dumps({'phase': phase, 'requires_review': str(exc)}), flush=True)
    finally:
        if target is not None:
            remove_app_copy(target)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--source', choices=SOURCES)
    parser.add_argument('--force', action='store_true'); args = parser.parse_args()
    if os.getuid() != 0:
        raise PermissionError('Supervisor requires the existing CRM service administrator')
    os.umask(0o077); STATE.mkdir(parents=True, exist_ok=True)
    import fcntl
    with (STATE / 'run.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Another server refresh owns the lock'); return
        file = STATE / 'state.json'
        state = json.loads(file.read_text()) if file.exists() else {}
        for source in (args.source,) if args.source else SOURCES:
            record = state.setdefault(source, {})
            if not args.force and not due(source, record, now()):
                continue
            prepare_attempt(source, record)
            logs = STATE / 'logs' / (source + '-' + now().strftime('%Y%m%dT%H%M%SZ'))
            logs.mkdir(parents=True)
            save(file, state); publish(state)
            try:
                if source == 'dari':
                    # Keep immutable old snapshots losslessly compressed, with
                    # full temporary-table restore verification before replacing
                    # their query rows. This is local maintenance, not collection.
                    command(app_command('-', '--organization', ORG, '--apply', seconds=900, stdin=True),
                            logs / 'history-storage.log', 960, input_path=CODE / 'archive_market_history.py')
                if shutil.disk_usage('/').free < RESERVE + 60 * 1024 ** 2:
                    raise RuntimeError('storage_low')
                refresh(source, record, logs)
            except Exception as exc:
                record.update(status='needs_attention', reason=str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
                print(json.dumps({'source': source, 'status': record['status'], 'reason': record['reason']}), flush=True)
            else:
                record.update(status='completed_with_gaps' if record.get('warnings') else 'completed', last_success=now().isoformat())
                record.pop('capture', None); record.pop('run_id', None)
            record['finished_at'] = now().isoformat()
            save(file, state); publish(state)


if __name__ == '__main__':
    main()
