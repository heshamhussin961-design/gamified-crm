"""A completed answer should not depend on a second, unrelated provider read."""
import json
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

import company_workflow_runner as runner
import openai_company_agents as provider
from modules import company_chat


def _workflow(monkeypatch, *, agent='salma', deliverable='text', status='completed',
              annotation=None, extra_output=None, reply='Internal brief'):
    store = MagicMock()
    store.actor_role.return_value = 'owner'
    store.heartbeat.return_value = True
    monkeypatch.setattr(runner, 'store', store)
    monkeypatch.setattr(runner, 'context_block', lambda *_: '')
    monkeypatch.setattr(runner.company_agent_runtime, 'budget_ok', lambda: True)
    monkeypatch.setattr(runner.company_agent_runtime, 'add_usage', MagicMock())
    monkeypatch.setattr(company_chat, '_file_key', lambda: 'test-only')
    api = MagicMock()
    api.responses.retrieve.side_effect = TimeoutError('file lookup unavailable')
    response = api.responses.create.return_value
    response.id = 'resp_synthetic'
    block = {'type': 'output_text', 'text': reply,
             'annotations': [annotation] if annotation else []}
    outputs = [{'type': 'message', 'content': [block]}]
    if extra_output:
        outputs.append(extra_output)
    response.model_dump.return_value = {
        'status': status, 'usage': {'input_tokens': 20, 'output_tokens': 10}, 'output': outputs,
    }
    monkeypatch.setattr(provider, 'client', lambda _: api)
    monkeypatch.setattr(provider, '_reserve', MagicMock())
    monkeypatch.setattr(provider, '_refund', MagicMock())
    monkeypatch.setattr(provider, '_brand_file', lambda *_: None)
    monkeypatch.setattr(provider, 'profile', lambda name: {
        'code': name == 'Hana', 'web': True, 'version': 'test',
        'model': 'gpt-6-astra', 'system': 'Synthetic workflow',
    })
    plan = {'title': 'QA', 'human_actions': [], 'steps': [
        {'id': 'draft', 'title': 'Brief', 'instruction': 'Draft', 'agent': agent,
         'deliverable': deliverable, 'depends_on': []},
        {'id': 'final', 'title': 'Summary', 'instruction': 'Summarize', 'agent': 'barq',
         'deliverable': 'text', 'depends_on': ['draft']},
    ]}

    def run(name, text, session, attachments=None):
        if name == 'Barq':
            reply = json.dumps(plan) if 'response_schema' in session else 'Summary'
            return reply, Decimal('.01'), {'state': 'ok'}
        session.update(enable_crm=False, enable_catalog=False)
        return runner.provider_call(name, text, session, attachments)

    job = {'id': str(uuid4()), 'created_by': str(uuid4()), 'organization_id': str(uuid4()),
           'instruction': 'Synthetic brief', 'budget_usd': Decimal('2')}
    runner.run_job(job, run=run)
    api.responses.create.assert_called_once()
    first_step = store.record_partial.call_args_list[0].args
    assert first_step[1] == 'draft' and first_step[2].startswith(reply)
    store.finish.assert_called_once()
    return store, api.responses.retrieve


def test_completed_text_survives_unavailable_file_service(monkeypatch):
    store, retrieve = _workflow(
        monkeypatch, annotation={'type': 'url_citation', 'url': 'https://example.org/'},
        extra_output={'type': 'web_search_call'},
    )
    assert store.finish.call_args.args[1] == 'succeeded'
    retrieve.assert_not_called()
    output = store.finish.call_args.kwargs['result']['outputs']['draft']
    assert output['artifacts'] == []
    assert output['provider_receipt']['sources'][0]['url'] == 'https://example.org/'
    assert Decimal(output['cost_usd']) > 0


@pytest.mark.parametrize('options', [
    {'agent': 'hana'},
    {'deliverable': 'file'},
    {'annotation': {'type': 'container_file_citation', 'file_id': 'test'}},
    {'extra_output': {'type': 'code_interpreter_call', 'container_id': 'test'}},
    {'extra_output': {'type': 'unknown_tool'}},
])
def test_possible_files_still_require_verification(monkeypatch, options):
    store, retrieve = _workflow(monkeypatch, **options)
    retrieve.assert_called_once_with('resp_synthetic')
    assert store.finish.call_args.args[1] == 'needs_review'
    store.finish_step.assert_not_called()


@pytest.mark.parametrize('status,reply,expected', [
    ('incomplete', 'Internal brief', 'failed'),
    ('completed', '', 'empty'),
])
def test_partial_file_reply_remains_blocked_without_replay(monkeypatch, status, reply, expected):
    store, retrieve = _workflow(monkeypatch, agent='hana', status=status, reply=reply, deliverable='file')
    assert store.finish.call_args.args[1] == 'blocked'
    retrieve.assert_not_called()
    store.finish_step.assert_not_called()
    assert store.record_partial.call_args.args[3]['state'] == expected
    assert store.record_partial.call_args.args[2] == reply


def test_successful_text_cannot_complete_missing_file(monkeypatch):
    collect = MagicMock(return_value=([], '', {}))
    monkeypatch.setattr(runner, 'collect_artifacts', collect)
    store, _ = _workflow(monkeypatch, agent='hana', deliverable='file')
    collect.assert_called_once()
    assert collect.call_args.kwargs['expect'] is True
    assert store.finish.call_args.args[1] == 'blocked'
    store.finish_step.assert_not_called()
