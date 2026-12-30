from contextlib import contextmanager

import pytest

import company_crm_tools
import salma_reelly as source
from company_evidence import catalogue_read_receipt
from tests.test_company_chat_handoff import response, setup_adapter

ORG = '00000000-0000-0000-0000-000000000001'


def connected(monkeypatch, tmp_path):
    monkeypatch.setenv('SALMA_REELLY_DIR', str(tmp_path))
    (tmp_path / (ORG + '.json')).touch()
    return {'enable_crm':True, 'crm_org':ORG, 'crm_actor':'employee', 'crm_persona':'salma'}


@pytest.mark.parametrize('mode,name,project', [('name','person@example.org',None), ('name','+971551112222',None),
    ('project',None,True), ('recent','ignored',None), ('fetch',None,1)])
def test_reject_private_or_unsupported_queries(mode,name,project):
    with pytest.raises(ValueError):
        source.arguments({'mode':mode,'name':name,'project_id':project})


def test_grant_scoped_to_company_salma_and_internal_context(tmp_path,monkeypatch):
    session=connected(monkeypatch,tmp_path)
    assert source.enabled(session)
    for override in ({'crm_org':'../secrets'}, {'crm_org':'00000000-0000-0000-0000-000000000002'},
                     {'crm_persona':'yusuf'}, {'enable_crm':False}, {'catalog_audience':'customer'}):
        assert not source.enabled({**session, **override})


@pytest.mark.parametrize('role,permitted', [('accountant',False), ('manager',True)])
def test_execute_authorizes_before_network_and_releases_db(tmp_path,monkeypatch,role,permitted):
    session=connected(monkeypatch,tmp_path)
    state=[]
    @contextmanager
    def access(_):
        state.append('open')
        try: yield None, ORG, 'employee', role, False
        finally: state.append('closed')
    def read(org,args):
        assert state==['open','closed'] and org==ORG
        return 'live'
    monkeypatch.setattr(company_crm_tools,'access',access)
    monkeypatch.setattr(source,'read',read)
    if permitted:
        assert company_crm_tools.execute(source.TOOL,{},session)=='live'
    else:
        with pytest.raises(PermissionError):
            company_crm_tools.execute(source.TOOL,{},session)


def test_prompt_routes_to_live_source_in_salma_chat(tmp_path,monkeypatch):
    session=connected(monkeypatch,tmp_path)
    session.update(require_web=True, prefer_reelly=True)
    first=response([{'type':'function_call','name':source.TOOL,'call_id':'read','arguments':'{"mode":"project","name":null,"project_id":2}'}])
    final=response([{'type':'message','content':[{'type':'output_text','text':'Result'}]}])
    monkeypatch.setattr(company_crm_tools,'execute',lambda *args:{'source':'Reelly','captured_at':'now','projects':[{'id':2,'name':'Example'}]})
    adapter,calls=setup_adapter(monkeypatch,[first,final])
    adapter.run('Salma','Check Reelly',session=session)
    assert calls[0]['tool_choice']=={'type':'function','name':source.TOOL}
    assert 'tool_choice' not in calls[1]
    assert adapter.last_run_meta()['catalogue_reads'][0]['projects'][0]['id']==2


def test_source_fields_receipt_and_quota():
    card=source.project_card({'id':2,'name':'Example','min_price':0,'sale_status_display':'Out of Stock',
        'url':'https://example.org','private_contact':'private'},False)
    assert card=={'id':2,'name':'Example','sale_status_display':'Out of Stock','url':'https://app.reelly.ai/projects/2'}
    receipt=catalogue_read_receipt(source.TOOL,{}, {'projects':[card],'captured_at':'checked'})
    assert receipt['source']=='Reelly' and receipt['captured_at']=='checked' and receipt['projects']==[card]
    with pytest.raises(source.SourceUnavailable,match='quota'):
        source.status(type('Response',(),{'status_code':429})())



@pytest.mark.parametrize('text,expected',[('أحدث مشاريع ريللي','recent'),('Reelly: latest','recent'),
    ('ريللي: ٢','project'),('Reelly: Creek Vista Heights','name'),('حلل مشروعات ريللي',None)])
def test_direct_query(text,expected):
    assert (source.direct_query(text) or {}).get('mode')==expected


def test_direct_answer_never_calls_paid_provider(tmp_path,monkeypatch):
    from modules import company_chat
    import company_agent_runtime,company_chat_handoff,company_contracts,core,rental_access
    connected(monkeypatch,tmp_path)
    for mod,attr,value in [(company_chat_handoff,'existing',None),(company_contracts,'enabled',False),
                           (core,'get_setting',{}),(rental_access,'enforced',False)]:
        monkeypatch.setattr(mod,attr,lambda *args,_value=value,**kw:_value)
    def paid(*args,**kwargs):
        pytest.fail('A direct source lookup invoked a paid model')
    monkeypatch.setattr(company_agent_runtime,'run',paid)
    monkeypatch.setattr(company_agent_runtime,'budget_ok',lambda:False)
    row={'id':2,'name':'Example','developer':'Builder','min_price':1000000,'price_currency':'AED',
         'url':'https://app.reelly.ai/projects/2'}
    monkeypatch.setattr(company_crm_tools,'execute',lambda name,args,session:
        {'projects':[row],'match':'id','total_matches':1,'captured_at':'2026-12-09T09:00:00+00:00'})
    reply=company_chat._answer({'request_id':'request','message':'ريللي: ٢'},'salma',ORG,'actor','owner')
    assert reply['cost_usd']==0 and reply['project_ids']==[2] and row['url'] in reply['reply']
    assert '13:00' in reply['reply'] and '1,000,000 AED' in reply['reply']


def test_direct_lookup_respects_installation_entitlement(monkeypatch):
    import rental_access
    from company_workflows import WorkflowError
    monkeypatch.setattr(rental_access,'enforced',lambda:True)
    monkeypatch.setattr(rental_access,'status',lambda org:{'active':False})
    with pytest.raises(WorkflowError):
        source.direct_reply(ORG,'employee',{'mode':'recent'},'en')

