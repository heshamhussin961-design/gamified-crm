"""Exercise estate transitions without any provider traffic."""
import json
from unittest.mock import MagicMock

import alerting
from scripts import estate_mobile_alerts as alerts
from scripts import monitor


def test_synchronous_webhook_reports_failure(monkeypatch):
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://example.invalid')
    monkeypatch.setattr(alerting, '_post', MagicMock(side_effect=OSError('offline')))
    assert alerting.send('test service unavailable', blocking=True) is False


def test_monitor_observations_survive_webhook_failure(monkeypatch):
    saved = {}
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://example.invalid')
    monkeypatch.setattr(alerting, 'send', MagicMock(side_effect=[False, True]))
    monkeypatch.setattr(monitor, '_save_state', saved.update)
    monkeypatch.setattr(monitor, '_load_state', saved.copy)
    monkeypatch.setattr(monitor, 'source_checks', lambda prev: [])
    monkeypatch.setattr(monitor, 'CHECKS', [('db', lambda db: (False, 'private'), True)])
    monitor.run(send_alerts=False)
    assert not saved
    monitor.run()
    assert saved['observations'] == {'db': False}
    assert saved['checks'] == {'db': True}
    monitor.run()
    assert saved['checks'] == {'db': False}
    assert alerting.send.call_count == 2


def test_probe_requires_explicit_maintenance_and_healthy_db(monkeypatch):
    read = MagicMock(side_effect=[
        (503, {'code': 'maintenance'}), (503, {}), (200, {}),
        (200, {'supabase_url': 'test'}), (503, {}),
        (200, {'supabase_url': 'test'}), (200, {'status': 'ok', 'db': 'up'}),
        OSError('timeout'),
    ])
    monkeypatch.setattr(alerts, 'read_json', read)
    assert [alerts.probe() for _ in range(6)] == [
        'maintenance', 'fault', 'fault', 'fault', 'healthy', 'fault']


def test_maintenance_then_recovery_and_fault_debounce(tmp_path):
    path = tmp_path / 'state.json'
    send = MagicMock(return_value={'accepted': 3, 'failed': 1})
    for value in ('maintenance', 'maintenance', 'healthy', 'fault', 'healthy', 'healthy',
                  'fault', 'healthy', 'fault', 'fault', 'fault', 'healthy', 'healthy'):
        alerts.tick(path, value, None, send)
    assert [c.args[0] for c in send.call_args_list] == [
        'maintenance', 'restored', 'fault', 'restored']
    assert json.loads(path.read_text())['report']['accepted'] == 3


def test_monitored_issue_and_pause_while_maintenance(tmp_path):
    path = tmp_path / 'state.json'
    send = MagicMock(return_value={'accepted': 2})
    for issues in ([], ['a'], ['a'], None, ['a', 'b'], ['b'], [], []):
        alerts.tick(path, 'healthy', issues, send)
    assert [c.args[0] for c in send.call_args_list] == ['fault', 'fault', 'restored']
    alerts.tick(path, 'maintenance', ['a'], send)
    alerts.tick(path, 'maintenance', [], send)
    assert send.call_count == 4
    send.assert_called_with('maintenance')


def test_old_monitor_file_is_not_a_recovery(tmp_path):
    p = tmp_path / 'status'
    assert alerts.issues(p, 0) is None
    p.write_text(json.dumps({'observations': {'db': False, 'ai': True}}))
    assert alerts.issues(p, p.stat().st_mtime + 1900) is None
    assert alerts.issues(p, p.stat().st_mtime + 2) == ['db']
    p.write_text('null')
    assert alerts.issues(p, p.stat().st_mtime) is None


def test_no_replay_after_uncertain_send_but_safe_preflight_retry(tmp_path):
    path = tmp_path / 'state.json'
    send = MagicMock(side_effect=[alerts.Unsent, RuntimeError('unconfirmed'), {}])
    import pytest
    with pytest.raises(alerts.Unsent):
        alerts.tick(path, 'maintenance', None, send)
    with pytest.raises(RuntimeError):
        alerts.tick(path, 'maintenance', None, send)
    alerts.tick(path, 'maintenance', None, send)
    assert send.call_count == 2
    assert json.loads(path.read_text())['report'] == {'unconfirmed': True}


def test_compose_does_not_start_app_or_forward_details(monkeypatch):
    from subprocess import CompletedProcess
    run = MagicMock(side_effect=[
        CompletedProcess([], 0, 'ESTATE_REPORT={"preview":false,"accepted":2,"staff":3}'),
        CompletedProcess([], 2, 'ESTATE_UNSENT'),
        CompletedProcess([], 0, 'ESTATE_REPORT={"preview":true}'),
    ])
    monkeypatch.setattr(alerts.subprocess, 'run', run)
    assert alerts.deliver('maintenance')['accepted'] == 2
    cmd = run.call_args.args[0]
    assert '--no-deps' in cmd and '--rm' in cmd and '--publish' not in cmd
    assert cmd[-1] == 'maintenance'
    import pytest
    with pytest.raises(alerts.Unsent):
        alerts.deliver('fault')
    with pytest.raises(RuntimeError):
        alerts.deliver('restored')
