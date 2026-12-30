"""Text-only conversation contract. No external client is invoked."""
import json
import uuid
from itertools import permutations

import pytest
from flask import Flask

import company_chat_handoff as chat
import company_workflows as flow


@pytest.mark.parametrize('sender,target', list(permutations(flow.AGENTS, 2)))
def test_two_way_conversation_has_distinct_sender_target_and_coordinator(sender, target, monkeypatch):
    from modules import company_agents

    calls = []
    monkeypatch.setattr(chat, 'allowed_for_request', lambda: set(flow.AGENTS))
    monkeypatch.setattr(company_agents, 'submit', lambda body, chat_origin=None:
                        calls.append(chat_origin) or {'workflow_id': 'lab-reference'})
    text = 'نحتاج مراجعة المسودة'
    payload = dict(persona=sender, message=text, request_id=str(uuid.uuid4()), direct_target=target)
    with Flask(__name__).test_request_context(json=payload):
        receipt = chat.dispatch(sender, dict(targets=[target], instruction=text, new_image=False))
    assert receipt['workflow_id'] == 'lab-reference' and len(calls) == 1
    origin = calls[0]
    assert origin['direct'] is True
    assert flow.visible_handoff(origin, set(flow.AGENTS)) == {'agent': sender, 'targets': [target]}
    steps = flow.parse_plan(flow.direct_plan(origin), set(flow.AGENTS))['steps']
    assert [s['agent'] for s in steps] == [sender, target, sender, 'barq']
    assert [s['id'] for s in steps] == ['request', 'draft', 'review', 'final']
    assert [s['depends_on'] for s in steps] == [[], ['request'], ['request', 'draft'], ['request', 'draft', 'review']]
    assert all(step['deliverable'] == 'text' and 'operation' not in step for step in steps)


def test_legacy_request_fingerprint_is_unchanged_and_new_peer_is_bound():
    import hashlib

    old = dict(persona='yusuf', message='مراجعة', file=None, mime_type=None, image_choice=None, budget_usd=None)
    expected = hashlib.sha256(json.dumps(old,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    assert chat.request_fingerprint(old) == expected
    sent = {chat.request_fingerprint({**old,'direct_target':peer}) for peer in ['dareen','mirna']}
    assert len(sent) == 2 and expected not in sent


@pytest.mark.parametrize('target', [None, '', 4, ['dareen'], 'unknown', 'yusuf'])
def test_malformed_or_self_direct_target_fails_before_queue(target, monkeypatch):
    monkeypatch.setattr(chat, 'allowed_for_request', lambda: set(flow.AGENTS))
    with (
        Flask(__name__).test_request_context(json={'persona':'yusuf','direct_target':target}),
        pytest.raises(flow.WorkflowError),
    ):
        chat.dispatch('yusuf', dict(targets=['dareen'], instruction='مراجعة', new_image=False))


@pytest.mark.parametrize('body', [{'file':'test'}, {'image_choice':'new'}, {'eval':True}, {'reset':True}])
def test_no_competing_action_in_a_direct_request(body, monkeypatch):
    monkeypatch.setattr(chat, 'allowed_for_request', lambda: set(flow.AGENTS))
    with (
        Flask(__name__).test_request_context(json={**body,'direct_target':'dareen'}),
        pytest.raises(flow.WorkflowError),
    ):
        chat.dispatch('yusuf', dict(targets=['dareen'], instruction='مراجعة', new_image=False))


def test_scope_denies_unavailable_sender_and_changed_or_multiple_recipients(monkeypatch):
    from modules import company_agents

    monkeypatch.setattr(company_agents, 'submit', lambda *a, **kw: pytest.fail('No registration'))
    monkeypatch.setattr(chat, 'allowed_for_request', lambda: {'barq','dareen'})
    with Flask(__name__).test_request_context(json={'direct_target':'dareen','request_id':str(uuid.uuid4())}):
        for sender,targets,text in [('yusuf',['dareen'],'مراجعة'),('barq',['barq'],'مراجعة'),
                                    ('barq',['barq','dareen'],'مراجعة'), ('barq',['dareen'],'كلم يوسف')]:
            with pytest.raises(flow.WorkflowError):
                chat.dispatch(sender,dict(targets=targets,instruction=text,new_image=False))


def test_visible_handoff_contains_no_unapproved_fields():
    origin = dict(agent='barq',targets=['mahmoud'],owner_request='private',request_fingerprint='internal')
    assert flow.visible_handoff(origin, {'barq','mahmoud'}) == {'agent':'barq','targets':['mahmoud']}
    for allowed in [{'barq'}, {'mahmoud'}, set()]:
        assert flow.visible_handoff(origin,allowed) is None
    for bad in [None,{},'invalid',dict(origin,targets=['barq',None]),dict(origin,targets=[{}]),
                dict(origin,agent={}),dict(origin,targets=['barq']*12),dict(origin,targets='barq')]:
        assert flow.visible_handoff(bad, set(flow.AGENTS)) is None


@pytest.mark.parametrize('sender,peer', [('yusuf','dareen'), ('dareen','yusuf'), ('barq','mahmoud'), ('mahmoud','barq')])
@pytest.mark.parametrize('resting', [True, False])
def test_explicit_recipient_from_persona_chat(client,fake_supabase,monkeypatch,sender,peer,resting):
    from contextlib import nullcontext
    from modules import company_agents
    import company_breaks

    calls=[]
    fake_supabase.set_table_default('employees',[{'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setattr(chat,'existing',lambda *args:None)
    monkeypatch.setattr(chat,'allowed_for_request',lambda:set(flow.AGENTS))
    monkeypatch.setattr(company_breaks,'chat_slot',lambda *a:nullcontext(resting))
    monkeypatch.setattr(company_agents,'submit',lambda body,chat_origin=None:
                        calls.append(chat_origin) or {'workflow_id':'sample','status':'queued'})
    from modules import company_chat
    import company_agent_runtime
    import company_chat_store

    monkeypatch.setattr(company_chat,'_identity',lambda p:('org','owner','owner'))
    monkeypatch.setattr(company_chat_store,'claim',lambda *a:nullcontext(None))
    monkeypatch.setattr(company_chat_store,'complete',lambda *a:None)
    monkeypatch.setattr(company_chat_store,'fail',lambda *a,**kw:None)
    monkeypatch.setattr(company_agent_runtime,'budget_ok',lambda:True)
    payload={'persona':sender,'direct_target':peer,'message':'راجع معايا صياغة العرض','request_id':str(uuid.uuid4())}
    res=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json=payload)
    assert res.status_code==200
    data=res.get_json()['data']
    assert data['workflow_id']=='sample' and ('استراحة' in data['reply'])==resting
    assert len(calls)==1 and calls[0]['direct'] and calls[0]['agent']==sender and calls[0]['targets']==[peer]
