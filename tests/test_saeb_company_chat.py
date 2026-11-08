import uuid
from contextlib import contextmanager
from types import SimpleNamespace
import pytest
import core,company_chat_store,company_chat_handoff,company_images,company_context
from modules import company_chat

@pytest.fixture
def chat_api(client,fake_supabase,monkeypatch):
    org,actor=(str(uuid.uuid4()) for _ in range(2));saved=[];settings={}
    fake_supabase.set_table_default('employees',[{'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setattr(company_chat,'_identity',lambda persona:(org,actor,'owner'))
    monkeypatch.setattr(core,'get_setting',lambda key,default=None,**kw:settings.get(key,default))
    monkeypatch.setattr(core,'set_setting',lambda key,value,*args:settings.update({key:value}))
    monkeypatch.setattr(company_chat_handoff,'existing',lambda *args:None)
    @contextmanager
    def claim(*args):yield None
    monkeypatch.setattr(company_chat_store,'claim',claim)
    monkeypatch.setattr(company_chat_store,'complete',lambda *args:saved.append(args[-1]))
    monkeypatch.setattr(company_chat_store,'fail',lambda *args,**kw:saved.append(('failed',args[-2:])))
    return client,saved,settings,actor

@pytest.mark.parametrize('message',['عايزك تعملي صورة','لا اعمليلي صورة مثلا عن ذكاء اصطناعي او شكله ايه'])
def test_real_image_phrase_returns_choices_before_paid_call(chat_api,monkeypatch,message):
    import company_agent_runtime
    client,saved,_,_=chat_api
    monkeypatch.setattr(company_agent_runtime,'run',lambda *args,**kw:pytest.fail('Free image choice must not call model'))
    r=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':'dareen','message':message,'request_id':str(uuid.uuid4())})
    assert r.status_code==200
    assert r.json['data']['choices']==['bank','new'] and saved[0]['cost_usd']==0

def test_direct_handoff_preserves_workflow_in_original_chat(chat_api,monkeypatch):
    client,saved,_,_=chat_api
    calls=[]
    monkeypatch.setattr(company_chat_handoff,'dispatch',lambda p,body,rid:calls.append((p,body)) or {'workflow_id':'receipt','reply':'assigned'})
    r=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':'yusuf','message':'خلي دارين تعمل عرض','request_id':str(uuid.uuid4())})
    assert r.status_code==200 and saved[0]['workflow_id']=='receipt'
    assert calls[0][0]=='yusuf' and calls[0][1]['targets']==['dareen']


@pytest.mark.parametrize('language,expected', [('en','en'),('ar','ar'),('zh','ar')])
def test_chat_language_reaches_model_without_persisting_between_requests(chat_api,monkeypatch,language,expected):
    import company_agent_runtime as runtime
    client,_,settings,_=chat_api
    seen=[]
    monkeypatch.setattr(company_chat,'_file_key',lambda:'test-signing')
    monkeypatch.setattr(company_chat,'_agent_files',lambda *a,**kw:('',None,{}))
    monkeypatch.setattr(company_context,'context_block',lambda *a:'')
    monkeypatch.setattr(runtime,'budget_ok',lambda:True)
    monkeypatch.setattr(runtime,'last_run_meta',lambda:{'state':'ok'})
    monkeypatch.setattr(runtime,'run',lambda *a,**kw:seen.append(kw['session']['ui_language']) or ('Hello',0))
    response=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':'noor','message':'Explain your role','language':language,'request_id':str(uuid.uuid4())})
    assert response.status_code==200 and seen==[expected]
    assert all('ui_language' not in value for value in settings.values() if isinstance(value,dict))

def test_malformed_upload_rejected_before_paid_image_reservation(monkeypatch):
    import openai_company_agents
    monkeypatch.setattr(openai_company_agents,'_reserve',lambda *args:pytest.fail('Bad image reserved money'))
    monkeypatch.setattr(company_chat,'_file_key',lambda:'test-signing')
    with pytest.raises(ValueError):
        company_images.generate('1080x1080','edit','actor',1,'new','owner',source={'file':'not_base64','mime_type':'image/png'})

def test_image_reference_is_forwarded_even_without_edit_keyword(chat_api,monkeypatch):
    import company_agent_runtime
    client,_,_,_=chat_api
    calls=[]
    monkeypatch.setattr(company_chat,'_file_key',lambda:'test-signing')
    monkeypatch.setattr(company_agent_runtime,'budget_ok',lambda:True)
    monkeypatch.setattr(company_images,'generate',lambda *args,**kw:calls.append(kw) or ({'url':'https://example.invalid/test.png'},0,''))
    r=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':'dareen','message':'اعملي صورة من المرجع المرفق','request_id':str(uuid.uuid4()),'image_choice':'new','file':'aGVsbG8=','mime_type':'image/png'})
    assert r.status_code==200 and calls[0]['source']['file']=='aGVsbG8='

def test_live_company_context_is_saeb_and_contains_no_barq_offers(monkeypatch):
    import offplan_catalog
    monkeypatch.setattr(offplan_catalog,'overview',lambda org:{'total':0})
    monkeypatch.setattr(core,'get_tenant',lambda:'org')
    monkeypatch.setattr(core,'get_setting',lambda *args,**kw:{})
    result=company_context.role_context('salma','owner')
    assert result['product']['company']=='AL SAEB العقارية'
    assert result['product']['industry']=='Real estate brokerage'
    assert '2000' not in str(result) and 'FAB' not in str(result) and 'ADIB' not in str(result)

def test_brand_is_real_uploaded_file_without_base64_prompt(monkeypatch):
    import openai_company_agents as adapter
    from pathlib import Path
    calls=[]
    api=SimpleNamespace(files=SimpleNamespace(create=lambda **kw:calls.append(kw) or SimpleNamespace(id='file-logo')))
    assert adapter._brand_file(api,'Dareen')=='file-logo'
    assert calls[0]['file'][1]==(Path(adapter.__file__).parent/'static/logo.png').read_bytes()
    assert adapter._brand_file(api,'Salma') is None and len(calls)==1
    monkeypatch.setattr(core,'get_tenant',lambda:'org')
    monkeypatch.setattr(core,'get_setting',lambda *args,**kw:{})
    asset=company_context.role_context('dareen','owner')['approved_brand_asset']
    assert 'base64' not in asset and 'saeb-logo.png' in asset['instruction']

def test_real_ledger_paginates_and_separates_currency_and_status(monkeypatch):
    rows=[{'id':i,'amount':'0.10','currency':'AED','status':'paid'} for i in range(1001)]
    rows+=[{'id':1001,'amount':'2','currency':'USD','status':'pending'},{'id':1002,'amount':'NaN','currency':'AED'}]
    class Query:
        def order(self,*args,**kw):return self
        def range(self,start,end):self.bounds=start,end;return self
        def execute(self):return SimpleNamespace(data=rows[self.bounds[0]:self.bounds[1]+1])
    monkeypatch.setattr(company_context,'_query',lambda *args:Query())
    result=company_context.ledger_summary('revenues','entry_date')
    assert result['count']==1003 and result['complete'] and result['invalid_amounts']==1
    assert result['by_currency_and_status']=={'AED / paid':'100.10','USD / pending':'2'}
