"""Exercise the HTTP route with a fake break clock and no external effects."""
from contextlib import contextmanager
import sys
from types import SimpleNamespace
import uuid

import pytest
import core
import company_chat_handoff as handoff
from company_workflows import AGENTS
from modules import company_agents
from modules import company_chat
import company_agent_runtime as runtime
import company_chat_store as store


@pytest.fixture
def chat(client, fake_supabase, monkeypatch):
    state = SimpleNamespace(waiting=True, active=False, queue=[], history=[], cached=None)
    fake_supabase.set_table_default('employees', [{'id': 'test-user-id', 'role': 'owner', 'is_active': True}])

    @contextmanager
    def slot(org, persona):
        assert org == 'org' and persona in AGENTS
        state.active = True
        try:
            yield state.waiting
        finally:
            state.active = False

    def submit(body, chat_origin):
        assert state.active
        state.queue.append((body, chat_origin))
        return {'workflow_id': 'task-42', 'status': 'queued', 'created': True}

    def post(message='راجع النتائج', persona='salma', **extras):
        return client.post('/api/agent/persona-chat', headers={'Authorization': 'Bearer fake-token'},
                           json={'persona': persona, 'request_id': str(uuid.uuid4()), 'message': message, **extras})

    monkeypatch.setitem(sys.modules, 'company_breaks', SimpleNamespace(chat_slot=slot))
    monkeypatch.setattr(handoff, 'allowed_for_request', lambda: set(AGENTS))
    monkeypatch.setattr(handoff, 'existing', lambda *a: state.cached)
    monkeypatch.setattr(company_agents, 'submit', submit)
    monkeypatch.setattr(runtime, 'budget_ok', lambda: True)
    monkeypatch.setattr(runtime, 'run', lambda *a, **kw: pytest.fail('No provider call during a break'))
    monkeypatch.setattr(core, 'get_setting', lambda *a, **kw: {})
    monkeypatch.setattr('company_context.context_block', lambda *a, **kw: '')
    @contextmanager
    def claim(*args):
        yield None

    monkeypatch.setattr(company_chat, '_identity', lambda p: ('org', 'test-user-id', 'owner'))
    monkeypatch.setattr(company_chat, '_file_key', lambda: 'test')
    monkeypatch.setattr(store, 'claim', claim)
    monkeypatch.setattr(store, 'complete', lambda *a: state.history.append(a[-1]))
    monkeypatch.setattr(store, 'fail', lambda *a, **kw: None)
    monkeypatch.setattr(company_chat, '_agent_files', lambda *a, **kw: ('', None, {}))
    monkeypatch.setattr(core, 'set_setting', lambda *a, **kw: None)
    return post, state


@pytest.mark.parametrize('persona', ['salma', 'barq'])
def test_queued_once_to_selected_agent(chat, persona):
    post, state = chat
    rid = str(uuid.uuid4())
    response = post(persona=persona, request_id=rid)
    assert response.status_code == 200
    result = response.json['data']
    assert result['workflow_id'] == 'task-42' and 'استراحة' in result['reply']
    assert state.history[-1]['workflow_id'] == result['workflow_id']
    assert not state.active
    (body, origin), = state.queue
    assert body['request_id'] == rid and body['instruction'] == 'راجع النتائج'
    assert origin['agent'] == persona and origin['targets'] == [persona]


def test_resumed_chat_rejoins_regular_provider_path_and_releases_slot(chat, monkeypatch):
    post, state = chat
    state.waiting = False

    def complete(*args, **kwargs):
        assert state.active
        return 'Ready', 0

    monkeypatch.setattr(runtime, 'run', complete)
    monkeypatch.setattr(runtime, 'last_run_meta', lambda: {'state': 'ok'})
    response = post(persona='noor')
    assert response.status_code == 200 and response.json['data']['reply'] == 'Ready'
    assert not state.active and not state.queue


def test_prior_workflow_receipt_is_free_and_not_enqueued_again(chat, monkeypatch):
    post, state = chat
    state.cached = {'reply': 'Done', 'workflow_id': 'prior', 'created': False}
    monkeypatch.setattr(runtime, 'budget_ok', lambda: False)
    assert post().json['data']['workflow_id'] == 'prior'
    assert not state.queue


def test_explicit_delegation_preserves_targets_and_role_restrictions(chat, monkeypatch):
    post, state = chat
    assert post('خلي دارين تعمل عرض').status_code == 200
    assert state.queue[0][1]['targets'] == ['dareen']
    monkeypatch.setattr(handoff, 'allowed_for_request', lambda: {'salma'})
    assert post('خلي محمود يحسب').status_code == 403
    assert not state.active and len(state.queue) == 1


def test_budget_limit_remains_effective(chat, monkeypatch):
    post, state = chat
    monkeypatch.setattr(runtime, 'budget_ok', lambda: False)
    assert post().status_code == 429
    assert not state.active and not state.queue


@pytest.mark.parametrize('payload', [
    {'file': 'YWJj', 'mime_type': 'application/pdf'},
    {'persona': 'dareen', 'message': 'اعملي صورة'},
    {'image_choice': 'new'},
])
def test_non_text_requests_are_not_silently_downgraded(chat, payload):
    post, state = chat
    assert post(**payload).status_code == 422
    assert not state.active and not state.queue


def test_credentials_cannot_reach_queue_or_history(chat):
    post, state = chat
    reply = post('password synthetic-secret-42')
    assert reply.status_code in (200, 422)
    assert not state.queue and 'synthetic-secret-42' not in str(state.history)
