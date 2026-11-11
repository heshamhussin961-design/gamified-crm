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


class Page:
    url = 'https://dxbinteract.com/'
    def __init__(self, text): self.text = text
    def locator(self, selector): return self
    def inner_text(self, **kwargs): return self.text


@pytest.mark.parametrize('body', ['Performing security verification', 'Verifying you are human', 'Too many requests', 'Access denied'])
def test_source_challenge_stops_collection(body):
    with pytest.raises(SourceUnavailable, match='source_access_warning'):
        guard(Page(body), 'dxbinteract.com')


def test_container_worker_has_its_own_timeout_and_never_translates_documents():
    args = runner.app_command('tools/translate_offplan_catalog.py', '--limit', '1', seconds=60)
    assert args[3:9] == ['timeout', '-s', 'TERM', '-k', '30', '60']
    source = (ROOT / 'tools/server_sources/run.py').read_text()
    assert "'--documents'" not in source and "'--ocr'" not in source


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
