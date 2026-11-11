"""Source coverage and tenant permissions must survive API and agent delivery."""
import pytest
import market_data as market
import offplan_agent_tools as tools
from company_evidence import catalogue_read_receipt

ORG='00000000-0000-0000-0000-000000000001'


def test_market_tool_is_company_scoped_and_keeps_source_limits(monkeypatch):
    monkeypatch.setattr(tools.core,'get_tenant',lambda:ORG)
    called=[]
    def search(org,args):
        called.append((org,args))
        return {'rows':[{'original':{'private':'not in prompt'},'price_aed':100,'source':'dxbinteract','coverage':'visible_sample'}],
                'totals':{'total':1},'trend':[],'warning':'partial saved source'}
    monkeypatch.setattr(market,'search',search)
    monkeypatch.setattr(market,'status',lambda org:{'sources':[{'key':'dxbinteract','snapshot':{'coverage':'visible_sample','captured_at':'2026-11-10'}}]})
    result=tools.execute('search_market_sales',{'query':'Tower','source':'dxbinteract','date_from':'2026-11-10'},{'enable_catalog':True})
    assert called[0][0]==ORG and called[0][1]['q']=='Tower' and called[0][1]['limit']==5
    assert result['sources'][0]['snapshot']['coverage']=='visible_sample' and 'original' not in result['rows'][0]
    receipt=catalogue_read_receipt('search_market_sales',{'query':'Tower'},result)
    assert receipt['rows'][0]['coverage']=='visible_sample' and receipt['warning']=='partial saved source'
    assert receipt['crm_url']=='/app/market-data' and 'not company revenue' in receipt['meaning']


@pytest.mark.parametrize('enabled,tenant',[(False,ORG),(True,None)])
def test_market_tool_requires_authorized_catalogue_scope(monkeypatch,enabled,tenant):
    monkeypatch.setattr(tools.core,'get_tenant',lambda:tenant)
    monkeypatch.setattr(market,'search',lambda *a:pytest.fail('Unauthorized read'))
    with pytest.raises(PermissionError):tools.execute('search_market_sales',{}, {'enable_catalog':enabled})


def test_market_api_ignores_foreign_org_parameter_and_preserves_failure(client,admin_supabase,monkeypatch):
    import modules.market_data as api
    monkeypatch.setattr(api,'organization',lambda:ORG)
    calls=[]
    monkeypatch.setattr(market,'search',lambda org,args:calls.append(org) or {'rows':[],'totals':{'total':0}})
    response=client.get('/api/market-data/sales?organization_id=another-company',headers={'Authorization':'Bearer test-token'})
    assert response.status_code==200 and calls==[ORG]
    def fail(*a):raise ValueError('invalid filter')
    monkeypatch.setattr(market,'search',fail)
    assert client.get('/api/market-data/sales',headers={'Authorization':'Bearer test-token'}).status_code==400


def test_market_routes_require_authentication(client,monkeypatch):
    monkeypatch.setattr(market,'search',lambda *a:pytest.fail('Anonymous read'))
    for route in ('status','sales','choices'):
        assert client.get('/api/market-data/'+route).status_code==401


def test_accountant_role_cannot_read_property_market(client,fake_supabase,monkeypatch):
    fake_supabase.set_table_default('employees',{'id':'test-user-id','role':'accountant'})
    monkeypatch.setattr(market,'status',lambda *a:pytest.fail('Forbidden read'))
    assert client.get('/api/market-data/status',headers={'Authorization':'Bearer test-token'}).status_code==403


def test_provider_market_call_dispatches_and_returns_evidence_not_team_error(monkeypatch):
    import json
    from tests.test_company_chat_handoff import setup_adapter,response
    first=response([{'type':'function_call','name':'search_market_sales','call_id':'market-call','arguments':json.dumps({'source':'dxbinteract'})}])
    second=response([{'type':'message','content':[{'type':'output_text','text':'300 saved of 376 source transactions'}]}])
    adapter,calls=setup_adapter(monkeypatch,[first,second]);reads=[]
    def execute(name,args,session):
        reads.append((name,args))
        return {'totals':{'total':300},'rows':[],'sources':[{'snapshot':{'source_total':376,'coverage':'visible_sample'}}]}
    monkeypatch.setattr(tools,'execute',execute)
    session={'enable_catalog':True,'request_budget_usd':'2'}
    reply,cost=adapter.run('Salma','Read saved market sales',session=session)
    assert reply=='300 saved of 376 source transactions' and len(reads)==1 and len(calls)==2
    assert calls[1]['input'][0]['call_id']=='market-call'
    assert adapter._local.meta['catalogue_reads'][0]['totals']['total']==300
    assert 'team_receipt' not in session
