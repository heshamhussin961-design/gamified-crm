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
