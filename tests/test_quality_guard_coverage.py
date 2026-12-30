"""Expanded guard coverage must catch defects, without counting generated output."""
import ast
from pathlib import Path

from tools import audit_wiring, lint_silent_except, route_snapshot


def write(root, path, source):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding='utf-8')


def test_react_and_typescript_calls_are_checked_in_both_directions(tmp_path, monkeypatch):
    write(tmp_path, 'crm-ui/src/Panel.tsx',
          "useApi<any>('/api/lead-batches'); api('/api/does-not-exist');")
    write(tmp_path, 'apps/mobile/src/push.ts', "api('/api/me/push-test', {});")
    monkeypatch.setattr(audit_wiring, 'ROOT', str(tmp_path))
    monkeypatch.setattr(audit_wiring, 'flask_routes', lambda: [
        ('/api/lead-batches', {'GET'}), ('/api/me/push-test', {'POST'})])
    missing, orphans, _, _ = audit_wiring.audit_calls()
    assert set(missing) == {'/api/does-not-exist'}
    assert orphans == []


def test_silent_exception_guard_skips_root_outputs_but_still_catches_source(tmp_path):
    bad = 'try:\n    operation()\nexcept Exception:\n    pass\n'
    write(tmp_path, 'output/report.py', bad)
    write(tmp_path, '.worktrees/old-checkout/module.py', bad)
    write(tmp_path, 'modules/source.py', bad)
    found = lint_silent_except.scan(str(tmp_path))
    assert found == [('modules/source.py', 3)]


def test_unknown_error_helper_is_not_automatically_exempted():
    handler = ast.parse('try:\n    operation()\nexcept Exception:\n    return _error()').body[0].handlers[0]
    assert lint_silent_except._is_silent(handler, 'modules/source.py')


def test_route_snapshot_preserves_qualified_guards_and_ignores_output(tmp_path, monkeypatch):
    source = "@bp.route('/api/test')\n@core.require_auth\ndef endpoint():\n    pass\n"
    write(tmp_path, 'module.py', source)
    write(tmp_path, 'output/copy.py', source.replace('@core.require_auth\n', ''))
    write(tmp_path, '.worktrees/old-checkout/copy.py', source.replace('@core.require_auth\n', ''))
    monkeypatch.setattr(route_snapshot, 'ROOT', str(tmp_path))
    assert route_snapshot._source_guards()['/api/test']['endpoint'] == ['@core.require_auth']
    write(tmp_path, 'module.py', source.replace('@core.require_auth\n', ''))
    assert route_snapshot._source_guards()['/api/test']['endpoint'] == []


def test_silent_exception_budget_was_not_raised():
    import json
    root = Path(__file__).parents[1]
    budget = json.loads((root / 'tools/silent_except_baseline.json').read_text())
    assert budget['max_silent'] <= 194
