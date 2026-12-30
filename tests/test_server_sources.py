"""Scheduling, source evidence and filesystem guards for the server collector."""
import importlib.util
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/server_sources'))
from common import SourceUnavailable, guard
import reelly

spec = importlib.util.spec_from_file_location('saeb_server_supervisor', ROOT / 'tools/server_sources/run.py')
runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)


def at(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


@pytest.mark.parametrize('source', ['dari', 'reelly'])
def test_storage_recovery_can_resume_same_day_without_relaxing_reserve(monkeypatch, source):
    from types import SimpleNamespace
    state = {'enabled': True, 'reason': 'storage_low', 'last_attempt': '2026-11-16T05:00:00+00:00'}
    monkeypatch.setattr(runner.shutil, 'disk_usage', lambda _: SimpleNamespace(free=runner.RESERVE+400*1024**2))
    assert runner.due(source, state, at('2026-11-16T05:30:00'))
    assert not runner.due(source, state, at('2026-11-16T05:15:00'))
    monkeypatch.setattr(runner.shutil, 'disk_usage', lambda _: SimpleNamespace(free=runner.RESERVE-1))
    assert not runner.due(source, state, at('2026-11-16T05:30:00'))
    state['enabled'] = False
    assert not runner.due(source, state, at('2026-11-17T05:30:00'))


def test_catalogue_stream_preserves_every_snapshot_and_checks_working_reserve(monkeypatch, tmp_path):
    from types import SimpleNamespace
    (tmp_path/'projects').mkdir()
    (tmp_path/'index.json').write_text(json.dumps({'count': 2, 'results': [{'id': 1}, {'id': 2}]}))
    (tmp_path/'status.json').write_text('{}')
    rows = [{'id': 1, 'text': 'Arabic عربي'}, {'id': 2, 'text': 'second'}]
    for row in rows:
        (tmp_path/'projects'/f"{row['id']}.json").write_text(json.dumps(row))
    monkeypatch.setattr(runner.shutil, 'disk_usage', lambda _: SimpleNamespace(free=runner.RESERVE+1024**2))
    chunks = list(runner.catalogue_chunks(tmp_path))
    assert [json.loads(x) for x in chunks[1:]] == rows
    assert json.loads(chunks[0])['index']['count'] == 2
    monkeypatch.setattr(runner.shutil, 'disk_usage', lambda _: SimpleNamespace(free=runner.RESERVE+1))
    with pytest.raises(RuntimeError, match='storage_low'):
        list(runner.catalogue_chunks(tmp_path))


def test_catalogue_stream_import_rejects_oversized_rows_before_loading():
    import io
    from tools.import_reelly_catalog import stream_rows
    with pytest.raises(ValueError, match='size'):
        list(stream_rows(io.BytesIO(b'x'*101), max_bytes=100))


def test_actual_stream_writer_stops_before_next_record_when_capacity_falls(monkeypatch):
    import io
    from types import SimpleNamespace
    from tools import import_reelly_catalog as importer
    free = [20*1024**3]
    monkeypatch.setattr(importer.shutil,'disk_usage',lambda _:SimpleNamespace(free=free[0]))
    rows = importer.stream_rows(io.BytesIO(b'{"id":1}\n{"id":2}\n'))
    assert next(rows)=={'id':1}
    free[0]=8*1024**3
    with pytest.raises(RuntimeError,match='storage_low'):next(rows)


def test_daily_schedule_uses_dubai_and_does_not_retry_failed_access_continuously():
    assert not runner.due('dari', {}, at('2026-11-12T04:59:00'))
    assert runner.due('dari', {}, at('2026-11-12T05:00:00'))
    assert not runner.due('dari', {'last_attempt': '2026-11-12T05:00:00+00:00'}, at('2026-11-12T05:15:00'))
    assert runner.due('dari', {'last_attempt': '2026-11-11T05:00:00+00:00'}, at('2026-11-12T05:00:00'))
    assert not runner.due('dxbinteract', {'enabled': False}, at('2026-11-12T05:00:00'))


def test_daily_catalogue_interval_survives_restart_and_runs_overnight():
    state = {'last_success': '2026-11-10T05:00:00+00:00'}
    assert not runner.due('reelly', state, at('2026-11-11T04:59:59'))
    assert runner.due('reelly', state, at('2026-11-11T05:00:00'))
    overnight = {'last_success': '2026-11-10T00:00:00+00:00'}
    assert runner.due('reelly', overnight, at('2026-11-11T00:00:00'))
    assert not runner.due('dari', overnight, at('2026-11-11T00:00:00'))
    assert runner.public_state({})['offplan_interval_hours'] == 24


def test_status_has_no_local_paths_or_process_details():
    state = {'dari': {'status': 'completed', 'last_success': '2026-11-11T08:00:00+00:00',
                      'capture': '/private/server/path', 'run_id': 'private-run'}}
    result = runner.public_state(state)
    assert result['executor'] == 'server' and result['agent'] == 'salma'
    assert 'private' not in json.dumps(result)


@pytest.mark.parametrize('success', ['2026-11-11T03:00:00+00:00', '2026-11-09T23:00:00+00:00'])
def test_daily_source_start_does_not_drift_with_archive_duration_or_retry_early(success):
    state = {'last_attempt': '2026-11-10T23:00:00+00:00', 'last_success': success}
    assert not runner.due('reelly', state, at('2026-11-11T22:59:59'))
    assert runner.due('reelly', state, at('2026-11-11T23:00:00'))


def test_capture_path_cannot_escape_or_reuse_another_source():
    with pytest.raises(ValueError): runner.capture_path({'capture': '/root'}, 'dari')
    with pytest.raises(ValueError): runner.capture_path({'capture': '/srv/saeb-browser/captures/../../root'}, 'dari')
    with pytest.raises(ValueError): runner.capture_path({'capture': '/srv/saeb-browser/captures/reelly-20261111T050000Z'}, 'dari')


def test_interrupted_job_retains_capture_and_import_identity_before_work(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, 'ROOT', tmp_path.resolve())
    monkeypatch.setattr(runner, 'now', lambda: at('2026-11-11T05:00:00'))
    record = {}
    runner.prepare_attempt('reelly', record)
    persisted = json.loads(json.dumps(record))
    assert persisted['capture'].endswith('reelly-20261111T050000Z')
    assert persisted['run_id'] and persisted['status'] == 'running'
    monkeypatch.setattr(runner, 'now', lambda: at('2026-11-12T05:00:00'))
    runner.prepare_attempt('reelly', persisted)
    assert persisted['capture'] == record['capture']
    assert persisted['run_id'] == record['run_id']


def test_optional_source_gap_is_not_an_access_bypass():
    row = {'complete': True, 'errors': [], 'sections': {k: {'status': 200} for k in reelly.SECTIONS}}
    assert reelly.verified_capture(row)
    row['complete'] = False; row['sections'].pop('parkings')
    row['errors'] = [{'section': 'parkings', 'error': 'Project source failed: 500'}]
    assert reelly.verified_capture(row) and row['complete'] is False
    for code in (401, 403, 429):
        row['errors'][0]['error'] = f'Source access paused: {code}'
        assert not reelly.verified_capture(row)


def test_network_recovery_retains_evidence_and_is_bounded(tmp_path):
    projects = tmp_path / 'projects'; projects.mkdir()
    row = {'id': 12, 'errors': [{'section': 'media', 'error': 'Failed to fetch'}]}
    (projects / '12.json').write_text(json.dumps(row))
    assert reelly.retain_network_retry(tmp_path, {12})
    assert reelly.retain_network_retry(tmp_path, {12})
    assert not reelly.retain_network_retry(tmp_path, {12})
    assert json.loads((tmp_path / 'network-error-history/12-1.json').read_text()) == row
    for code in (401, 403, 429):
        row['id'] = code; row['errors'][0]['error'] = f'Source access paused: {code}'
        (projects / f'{code}.json').write_text(json.dumps(row))
        assert not reelly.retain_network_retry(tmp_path, {code})


@pytest.mark.parametrize('access_stop', [None, 'Source access paused: 401', 'Source access paused: 403', 'Source access paused: 429'])
def test_native_session_streams_saved_projects_without_page_reloads_or_access_retries(monkeypatch, tmp_path, access_stop):
    from types import SimpleNamespace
    class CDP:
        def send(self, method, *args): return {'identifier': 'test-hook'}
        def detach(self): pass
    class BrowserPage:
        url = 'https://find.reelly.io/projects/2390'
        context = SimpleNamespace(new_cdp_session=lambda _: CDP())
        visits = 0
        renewals = 0
        completed = []
        batches = 0
        def goto(self, *a, **k): self.visits += 1
        def wait_for_function(self, *a, **k): pass
        def wait_for_timeout(self, *a): pass
        def evaluate(self, expression, value=None):
            if expression == '(ids)=>window.__saebCatalogCompleted=ids': self.completed = value
            if expression == 'window.__saebCatalogJob.index':
                return {'count': 2, 'results': [{'id': n, 'has_project_access': True} for n in (1, 2)]}
            if expression == 'window.__saebCatalogJob.stop_after_current=true': self.renewals += 1
            if 'rows:j.queue.splice' in expression:
                self.batches += 1
                n = self.batches
                assert n not in self.completed, 'Completed projects must not be recollected after renewal'
                row = {'id': n, 'complete': True, 'errors': [], 'sections': {k: {'status': 200} for k in reelly.SECTIONS}}
                return {'rows': [row], 'status': {'running': False, 'queued': 1 if n == 1 and not access_stop else 0, 'failed': [], 'stopped': access_stop}}
    page = BrowserPage()
    monkeypatch.setattr(reelly, 'source_page', lambda *a: page)
    monkeypatch.setattr(reelly, 'guard', lambda *a: None)
    monkeypatch.setattr(reelly, 'space', lambda *a: None)
    if access_stop:
        with pytest.raises(SourceUnavailable, match='reelly_source_access_paused'): reelly.collect(None, tmp_path)
        assert page.visits == 1, 'Access errors must never trigger another page load in the attempt'
    else:
        assert reelly.collect(None, tmp_path)['captured'] == 2
        assert page.visits == 1 and page.batches == 2, 'Drain the final queue without reloading the source page'
    assert page.renewals == 0, 'Native session renewal does not require navigation'


class Page:
    url = 'https://dxbinteract.com/'
    def __init__(self, text): self.text = text
    def locator(self, selector): return self
    def inner_text(self, **kwargs): return self.text


def test_native_page_startup_settles_without_retrying_collector_access_errors():
    import subprocess
    subprocess.run(['node', str(ROOT / 'tests/reelly_reader_lifecycle.cjs'),
                    str(ROOT / 'tools/reelly_browser/saeb-reelly-hook.js')], check=True)


def test_native_client_gets_current_site_session_without_credentials_or_unscoped_calls():
    import subprocess
    subprocess.run(['node', str(ROOT / 'tests/reelly_native_client.cjs'),
                    str(ROOT / 'tools/reelly_browser/saeb-reelly-native.js')], check=True)


def test_server_uses_native_adapter_and_stops_if_source_client_layout_changes(monkeypatch, tmp_path):
    from types import SimpleNamespace
    installed = []
    class CDP:
        def send(self, method, params=None):
            if method == 'Page.addScriptToEvaluateOnNewDocument': installed.append(params['source'])
            return {'identifier': 'native-hook'}
        def detach(self): pass
    class BrowserPage:
        url = 'https://find.reelly.io/projects/2390'
        context = SimpleNamespace(new_cdp_session=lambda _: CDP())
        def goto(self, *a, **k): pass
        def wait_for_function(self, *a, **k): pass
        def evaluate(self, expression, value=None):
            if expression == 'window.__saebCatalogReader.status().failure': return 'reelly_native_client_unavailable'
            if '__saebCatalogReader?.stop()' in expression: return None
            raise AssertionError('No source read may occur after native client layout failure')
    monkeypatch.setattr(reelly, 'source_page', lambda *a: BrowserPage())
    monkeypatch.setattr(reelly, 'guard', lambda *a: None)
    monkeypatch.setattr(reelly, 'space', lambda *a: None)
    with pytest.raises(SourceUnavailable, match='reelly_native_client_unavailable'):
        reelly.collect(None, tmp_path)
    assert installed == [(ROOT / 'tools/reelly_browser/saeb-reelly-native.js').read_text(encoding='utf8')]


@pytest.mark.parametrize('status', [401, 403, 429])
def test_document_access_warning_stops_before_native_client_discovery(monkeypatch, tmp_path, status):
    from types import SimpleNamespace
    class CDP:
        def send(self, *a): return {'identifier': 'hook'}
        def detach(self): pass
    class BrowserPage:
        url = 'https://find.reelly.io/projects/2390'
        context = SimpleNamespace(new_cdp_session=lambda _: CDP())
        def goto(self, *a, **k): return SimpleNamespace(status=status)
        def wait_for_function(self, *a, **k): raise AssertionError('Access checkpoint must not start discovery')
        def evaluate(self, expression, value=None): assert '__saebCatalogReader?.stop()' in expression
    monkeypatch.setattr(reelly, 'source_page', lambda *a: BrowserPage())
    monkeypatch.setattr(reelly, 'guard', lambda *a: None)
    monkeypatch.setattr(reelly, 'space', lambda *a: None)
    with pytest.raises(SourceUnavailable, match='source_access_warning'):
        reelly.collect(None, tmp_path)


@pytest.mark.parametrize('code', [401, 403, 429])
def test_index_access_failure_is_actionable_before_job_exists(monkeypatch, tmp_path, code):
    from types import SimpleNamespace
    class CDP:
        def send(self, *a): return {'identifier': 'hook'}
        def detach(self): pass
    class BrowserPage:
        url = 'https://find.reelly.io/projects/2390'
        context = SimpleNamespace(new_cdp_session=lambda _: CDP())
        visits = 0
        def goto(self, *a, **k): self.visits += 1
        def wait_for_function(self, *a, **k): pass
        def evaluate(self, expression, value=None):
            if 'Open an authenticated accessible project page first' in expression:
                raise RuntimeError(f'Page.evaluate: Error: Source access paused: {code}')
    page = BrowserPage()
    monkeypatch.setattr(reelly, 'source_page', lambda *a: page)
    monkeypatch.setattr(reelly, 'guard', lambda *a: None)
    monkeypatch.setattr(reelly, 'space', lambda *a: None)
    with pytest.raises(SourceUnavailable, match='reelly_source_access_paused'):
        reelly.collect(None, tmp_path)
    assert page.visits == 1


@pytest.mark.parametrize('body', ['Performing security verification', 'Verifying you are human', 'Too many requests', 'Access denied', 'Vercel Security Checkpoint', 'Failed to verify your browser'])
def test_source_challenge_stops_collection(body):
    with pytest.raises(SourceUnavailable, match='source_access_warning'):
        guard(Page(body), 'dxbinteract.com')


def test_container_worker_has_its_own_timeout_and_never_translates_documents():
    args = runner.app_command('tools/translate_offplan_catalog.py', '--limit', '1', seconds=60)
    assert args[3:9] == ['timeout', '-s', 'TERM', '-k', '30', '60']
    source = (ROOT / 'tools/server_sources/run.py').read_text()
    assert "'--documents'" not in source and "'--ocr'" not in source


@pytest.mark.parametrize('gap', [False, True])
def test_import_receipt_distinguishes_saved_source_gaps(tmp_path, gap):
    file = tmp_path / 'import.log'
    summary = {'complete': not gap, 'collected': 3, 'imported': 3, 'incomplete': [9] if gap else [], 'missing': []}
    file.write_text('Importer started\n' + json.dumps(summary) + '\n')
    result = runner.import_coverage(file)
    assert result == {'source_complete': not gap, 'source_sections_missing': int(gap), 'collected': 3, 'imported': 3}


@pytest.mark.parametrize('failure', ['missing', 'failed', 'country_unverified', 'source_stopped'])
def test_import_receipt_cannot_mark_uncollected_or_unverified_projects_as_success(tmp_path, failure):
    file = tmp_path / 'import.log'
    summary = {'complete': False, 'collected': 2, 'imported': 2, 'incomplete': [9], 'missing': []}
    summary[failure] = [17] if failure != 'source_stopped' else 'Source access paused: 401'
    file.write_text(json.dumps(summary))
    with pytest.raises(RuntimeError, match='reelly_import_incomplete'):
        runner.import_coverage(file)


def test_importer_without_a_valid_receipt_is_not_success(tmp_path):
    file = tmp_path / 'import.log'; file.write_text('Unexpected output\n{}\n')
    with pytest.raises(RuntimeError, match='reelly_import_receipt_missing'):
        runner.import_coverage(file)


@pytest.mark.parametrize(('content', 'expected'), [
    ('{"storage_low":false,"source_stop":false}\nKeyboardInterrupt', 'source_step_failed'),
    ('{"storage_low":true,"source_stop":false}', 'storage_low'),
    ('{"storage_low":false,"source_stop":true}', 'source_access_warning'),
    ('{"storage_low":false}\nRuntimeError: catalogue_storage_low_or_size_limit', 'storage_low'),
    ('common.SourceUnavailable: reelly_source_access_paused', 'reelly_source_access_paused'),
    ('{"error":"source_http_429"}', 'source_access_warning'),
    ('{"reason":"dubai_owner_login_required"}', 'dubai_owner_login_required'),
])
def test_failure_reason_requires_an_actual_warning_not_a_false_progress_flag(content, expected):
    assert runner.failure_reason(content) == expected


def test_market_manifest_accepts_independent_source_but_rejects_duplicates(tmp_path, monkeypatch):
    from tools.refresh_market_data import load_manifest
    import market_data
    from datetime import timedelta
    content = b'official-export'
    (tmp_path / 'dari.csv').write_bytes(content)
    monkeypatch.setattr(market_data, 'parse_dari', lambda _: [{'sale_date': '2026-11-10'}])
    item = {'source': 'dari', 'file': 'dari.csv', 'sha256': market_data.checksum(content),
            'captured_at': (datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat(),
            'source_total': 1, 'coverage': 'full_export'}
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'sources': [item]}))
    assert len(load_manifest(manifest)) == 1
    manifest.write_text(json.dumps({'sources': [item, item]}))
    with pytest.raises(ValueError): load_manifest(manifest)
    item['file'] = '../outside.csv'
    manifest.write_text(json.dumps({'sources': [item]}))
    with pytest.raises(ValueError): load_manifest(manifest)


def test_private_capture_is_assigned_to_container_user_before_import(tmp_path, monkeypatch):
    from types import SimpleNamespace
    (tmp_path / 'manifest.json').write_text('{}')
    calls = []
    monkeypatch.setattr(runner.shutil, 'disk_usage', lambda _: SimpleNamespace(free=20*1024**3))
    monkeypatch.setattr(runner.subprocess, 'run', lambda args, **kwargs: calls.append(args))
    monkeypatch.setattr(runner.subprocess, 'check_output', lambda *a, **k: b'[1000, 1000]')
    target = runner.copy_into_app(tmp_path)
    assert calls[1][:2] == ['docker', 'cp']
    assert calls[2][:5] == ['docker', 'exec', '-u', '0', 'alsaeb-crm']
    assert calls[2][-3:] == [target, '1000', '1000']
    monkeypatch.setattr(runner.subprocess, 'check_output', lambda *a, **k: b'[0, 0]')
    with pytest.raises(ValueError, match='unprivileged'):
        runner.copy_into_app(tmp_path)
