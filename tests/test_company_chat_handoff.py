import json
import uuid
from types import SimpleNamespace
import pytest
from flask import Flask,request
import company_chat_handoff as h
from company_workflows import AGENTS,WorkflowError


@pytest.mark.parametrize('origin',list(AGENTS))
@pytest.mark.parametrize('target',list(AGENTS))
def test_every_chat_can_register_every_specialist(origin,target,monkeypatch):
    from modules import company_agents
    captured=[]
    monkeypatch.setattr(h,'allowed_for_request',lambda:set(AGENTS))
    monkeypatch.setattr(company_agents,'submit',lambda body,chat_origin=None:captured.append((body,chat_origin)) or {'workflow_id':'real-ledger-id','status':'queued'})
    name=h.ALIASES[target][0]
    text='خلي '+name+' يعمل المطلوب'
    assert target in h.explicit_targets(text)
    with Flask(__name__).test_request_context(json={'message':text,'request_id':str(uuid.uuid4())}):
        request.user_id='actor'
        result=h.dispatch(origin,{'targets':[target],'instruction':text,'new_image':False})
    assert result['workflow_id']=='real-ledger-id' and result['persona']==origin
    assert captured[0][1]['agent']==origin and captured[0][1]['targets']==[target]


@pytest.mark.parametrize('text',['ماتخليش دارين تعمل صورة','ليه خلي دارين يعمل كده','هل أقول ليوسف يعمل حاجة','لا تخلي محمود يسجل'])
def test_questions_and_negative_commands_do_not_fast_dispatch(text):
    assert h.explicit_targets(text)==[]


def test_cross_agent_handoff_cannot_bypass_financial_role(monkeypatch):
    monkeypatch.setattr(h,'allowed_for_request',lambda:set(AGENTS)-{'mahmoud'})
    with Flask(__name__).test_request_context(json={'message':'خلي محمود يحسب','request_id':str(uuid.uuid4())}), pytest.raises(WorkflowError,match='صلاحيات'):
        h.dispatch('dareen',{'targets':['mahmoud'],'instruction':'احسب','new_image':False})


def test_image_handoff_waits_for_actual_image_choice_without_queuing(monkeypatch):
    from modules import company_agents
    monkeypatch.setattr(h,'allowed_for_request',lambda:set(AGENTS))
    monkeypatch.setattr(company_agents,'submit',lambda *a,**k:pytest.fail('Unselected image was queued'))
    with Flask(__name__).test_request_context(json={'message':'خلي دارين تعمل صورة'}):
        r=h.dispatch('yusuf',{'targets':['dareen'],'instruction':'صورة','new_image':True})
    assert r['choices']==['new'] and 'workflow_id' not in r


@pytest.mark.parametrize('text,wanted',[
 ('عايزك تعملي صورة',True),('لا اعملي صورة مثلا عن ذكاء اصطناعي او شكله ايه',True),
 ('لا، اعملي صورة عن الذكاء الاصطناعي',True),('خلي دارين تعمل صورة',True),
 ('لا اعمليلي صورة مثلا عن ذكاء اصطناعي او شكله ايه',True),('عايزك تعمليلي صورة',True),
 ('لا تعملي صورة',False),('ماتعمليش صورة',False),('عايزك تعملي نص فقط من غير صور',False),
 ('اعملي وصف لصورة بس بدون توليد',False)])
def test_actual_owner_image_phrases_and_negative_controls(text,wanted):
    from modules.company_chat import _wants_image
    assert _wants_image(text)==wanted


def setup_adapter(monkeypatch,responses):
    import openai_company_agents as adapter
    monkeypatch.setattr(adapter,'profile',lambda name:{'model':'gpt-6-astra','system':'company','version':'v','web':name=='Salma','code':False})
    monkeypatch.setattr(adapter,'_reserve',lambda x:None);monkeypatch.setattr(adapter,'_refund',lambda x:None)
    import company_agent_runtime
    monkeypatch.setattr(company_agent_runtime,'add_usage',lambda *a,**k:None)
    calls=[]
    def create(**kwargs):
        calls.append(kwargs);value=responses.pop(0)
        return SimpleNamespace(id=value['id'],model_dump=lambda:value)
    monkeypatch.setattr(adapter,'client',lambda timeout:SimpleNamespace(responses=SimpleNamespace(create=create)))
    return adapter,calls


def response(outputs):return {'id':'response-'+str(uuid.uuid4()),'status':'completed','usage':{'input_tokens':10,'output_tokens':10},'output':outputs}


def test_typed_delegation_has_receipt_and_resolves_tool_call_on_next_message(monkeypatch):
    first=response([{'type':'function_call','name':'delegate_to_team','call_id':'call-1','arguments':json.dumps({'targets':['mahmoud'],'instruction':'Calculate','new_image':False})}])
    second=response([{'type':'message','content':[{'type':'output_text','text':'The receipt is available'}]}])
    adapter,calls=setup_adapter(monkeypatch,[first,second]);executed=[]
    monkeypatch.setattr(h,'dispatch',lambda origin,value:executed.append((origin,value)) or {'reply':'التكليف مسجل','workflow_id':'job-1'})
    session={'enable_team_handoff':True,'team_allowed_agents':list(AGENTS),'chat_persona':'dareen'}
    reply,_=adapter.run('Dareen','Ask accountant',session=session)
    assert reply=='التكليف مسجل' and len(executed)==1
    assert session['team_receipt']['workflow_id']=='job-1' and session['pending_tool_outputs'][0]['call_id']=='call-1'
    adapter.run('Dareen','Status?',session=session)
    assert calls[1]['previous_response_id']==first['id']
    assert calls[1]['input'][0]['type']=='function_call_output'
    assert 'pending_tool_outputs' not in session and 'team_receipt' not in session


def test_salma_forced_search_returns_actual_provider_citation(monkeypatch):
    value=response([{'type':'web_search_call'}, {'type':'message','content':[{'type':'output_text','text':'Verified company fact',
      'annotations':[{'type':'url_citation','url':'https://example.org/company','title':'Company official site'}]}]}])
    adapter,calls=setup_adapter(monkeypatch,[value])
    reply,_=adapter.run('Salma','Research company',session={'require_web':True})
    assert calls[0]['tool_choice']=={'type':'web_search'}
    assert 'https://example.org/company' in reply
    meta=adapter.last_run_meta();assert meta['web_calls']==1 and len(meta['sources'])==1




def test_direct_peer_and_self_assignment_use_separate_request_fingerprints():
    from company_chat_handoff import request_fingerprint
    request = {'persona': 'yusuf', 'message': 'Draft a synthetic brief'}
    baseline = request_fingerprint(request)
    assert baseline == request_fingerprint(dict(request, assign_to_persona=False))
    fingerprints = {baseline, request_fingerprint(dict(request, assign_to_persona=True))}
    for peer in ('dareen', 'mirna'):
        fingerprints.add(request_fingerprint(dict(request, direct_target=peer)))
    assert len(fingerprints) == 4
