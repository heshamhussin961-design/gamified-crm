"""Negative tests for the opt-in office verification CLI. No sockets or keys."""
import pytest


def test_rejects_non_fixture_urls_before_any_connection(monkeypatch):
    from tools.estate_qa import agents

    monkeypatch.setenv('LOCAL_PG_DSN', agents.DSN)
    monkeypatch.setenv('LOCAL_POSTGREST_URL', agents.REST)
    for invalid in (agents.DSN + '?host=example.invalid', agents.DSN.replace('test_saeb', 'live')):
        monkeypatch.setenv('LOCAL_PG_DSN', invalid)
        with pytest.raises(agents.Refuse):
            agents.check_target()
    monkeypatch.setenv('LOCAL_PG_DSN', agents.DSN)
    monkeypatch.setenv('LOCAL_POSTGREST_URL', 'https://example.invalid')
    with pytest.raises(agents.Refuse):
        agents.check_target()


def test_receipt_requires_unique_completed_provider_outputs():
    from tools.estate_qa import agents

    steps = []
    for role in agents.TASKS:
        output = {'agent': role, 'reply': 'A synthetic reply', 'provider_state': 'ok',
                  'provider_receipt': {'response_id': 'fixture_' + role, 'web_calls': 0},
                  'artifacts': []}
        steps.append({'step_key': role, 'agent': role, 'output': output, 'status': 'succeeded'})
    events = [{'kind': 'usage', 'details': {'phase': phase}} for phase in ['planning', *agents.TASKS]]
    row = {'status': 'succeeded', 'cost_usd': 0.5, 'uncertain_reserved_usd': 0,
           'events': events, 'steps': steps,
           'result': {'summary': 'A synthetic reply', 'external_actions_executed': False,
                      'outputs': {s['step_key']: s['output'] for s in steps}}}
    agents.validate(row)
    for key, value in [('status', 'blocked'), ('uncertain_reserved_usd', 1),
                       ('events', events[1:]), ('steps', steps[1:])]:
        with pytest.raises(agents.Refuse):
            agents.validate({**row, key: value})
    steps[0]['output']['provider_receipt'] = steps[1]['output']['provider_receipt']
    with pytest.raises(agents.Refuse):
        agents.validate(row)
