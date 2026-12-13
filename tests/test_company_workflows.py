from decimal import Decimal
from types import SimpleNamespace
import pytest
from company_workflows import AGENTS,WorkflowError,parse_plan
import openai_company_agents as adapter
def plan():
    return {'title':'Research and write','steps':[
        {'id':'research','agent':'salma','title':'Sources','instruction':'Find sources'},
        {'id':'write','agent':'mirna','title':'Draft','instruction':'Use sources','depends_on':['research']},
        {'id':'deliver','agent':'barq','title':'Review','instruction':'Check delivery','depends_on':['research','write']}],
        'human_actions':[]}

def test_plan_reorders_dependencies_and_requires_final_receipts():
    value=plan();value['steps'].reverse()
    result=parse_plan(value)
    assert [s['id'] for s in result['steps']]==['research','write','deliver']
    value=plan();value['steps'][-1]['depends_on']=['write']
    with pytest.raises(WorkflowError):parse_plan(value)

@pytest.mark.parametrize('change', ['cycle','unknown','privilege','duplicate','tool','image','ticket'])
def test_untrusted_plan_cannot_add_execution_or_invalid_dependencies(change):
    value=plan()
    if change=='cycle':value['steps'][0]['depends_on']=['write']
    if change=='unknown':value['steps'][0]['depends_on']=['missing']
    if change=='privilege':value['steps'][0]['agent']='mahmoud'
    if change=='duplicate':value['steps'][1]['id']='research'
    if change=='tool':value['steps'][0]['shell']='delete'
    if change=='image':value['steps'][0]['deliverable']='image'
    if change=='ticket':value['steps'][0]['deliverable']='ticket'
    with pytest.raises(WorkflowError):parse_plan(value,set(AGENTS)-{'mahmoud'})

def fake_profile(name):
    return {'model':'gpt-6-astra','system':'safe','web':False,'code':False,'version':'test'}

def test_bad_attachment_never_reserves_or_calls_provider(monkeypatch):
    monkeypatch.setattr(adapter,'profile',fake_profile)
    monkeypatch.setattr(adapter,'_reserve',lambda amount:pytest.fail('Invalid input reserved money'))
    with pytest.raises(ValueError):
        adapter.run('Barq','hello',attachments=[{'source':{'type':'url'}}])

def test_missing_key_never_reserves_money(monkeypatch):
    monkeypatch.setattr(adapter,'profile',fake_profile)
    monkeypatch.delenv('OPENAI_API_KEY',raising=False);monkeypatch.delenv('OPENAI_KEY',raising=False)
    monkeypatch.setattr(adapter,'_reserve',lambda amount:pytest.fail('Missing key reserved money'))
    with pytest.raises(WorkflowError) as missing:
        adapter.run('Barq','hello')
    assert missing.value.status == 424


def test_over_cap_is_a_known_failure_before_sending(monkeypatch):
    import core, company_agent_runtime, rental_access
    monkeypatch.setattr(rental_access, 'enforced', lambda: False)
    monkeypatch.setattr(company_agent_runtime, 'daily_cap', lambda: 1)
    monkeypatch.setattr(core, 'update_setting', lambda key, fn, **kwargs: fn(0.9))
    with pytest.raises(WorkflowError) as exceeded:
        adapter._reserve(Decimal('0.2'))
    assert exceeded.value.status == 429


@pytest.mark.parametrize('name', [name.title() for name in AGENTS])
def test_english_chat_overrides_default_style_without_mutating_profile(monkeypatch,name):
    config=fake_profile(name);calls=[]
    def create(**kwargs):
        calls.append(kwargs)
        raise TimeoutError('synthetic provider stop')
    monkeypatch.setattr(adapter,'profile',lambda _:config)
    monkeypatch.setattr(adapter,'client',lambda _:SimpleNamespace(responses=SimpleNamespace(create=create)))
    monkeypatch.setattr(adapter,'_reserve',lambda _:None)
    with pytest.raises(TimeoutError):adapter.run(name,'Explain your role',session={'ui_language':'en'})
    assert 'Write your response entirely in English' in calls[0]['instructions']
    assert 'without Arabic suffixes' in calls[0]['instructions']
    assert config['system']=='safe'

def test_timeout_is_not_retried_or_fallen_back(monkeypatch):
    calls=[];reservations=[];session={}
    def create(**kwargs):calls.append(kwargs);raise TimeoutError('unknown')
    monkeypatch.setattr(adapter,'profile',fake_profile)
    monkeypatch.setattr(adapter,'client',lambda timeout:SimpleNamespace(responses=SimpleNamespace(create=create)))
    monkeypatch.setattr(adapter,'_reserve',reservations.append)
    monkeypatch.setattr(adapter,'_refund',lambda amount:pytest.fail('Unknown bill refunded'))
    with pytest.raises(TimeoutError):adapter.run('Barq','hello',session=session)
    assert session['uncertain'] and len(calls)==len(reservations)==1
    with pytest.raises(RuntimeError):adapter.run('Barq','hello',session=session)
    assert len(calls)==1

def test_workflow_budget_checked_before_paid_post(monkeypatch):
    monkeypatch.setattr(adapter,'profile',fake_profile)
    monkeypatch.setattr(adapter,'client',lambda timeout:object())
    monkeypatch.setattr(adapter,'_reserve',lambda amount:pytest.fail('Exceeded workflow budget'))
    with pytest.raises(WorkflowError):adapter.run('Barq','hello',session={'request_budget_usd':'0.01'})

def test_all_eleven_profiles_are_openai_and_have_fixed_authority():
    from company_agent_profiles import profile
    for key in AGENTS:
        cfg=profile(key.title())
        assert cfg['model'].startswith('gpt-')
        assert 'Approval authority is fixed' in cfg['system']
        assert cfg['version'].startswith('openai-')

def test_accountant_cannot_delegate_into_unrelated_company_data():
    from company_workflow_runner import allowed_agents
    assert allowed_agents('accountant')=={'barq','mahmoud'}
    assert 'mahmoud' not in allowed_agents('manager')

@pytest.mark.parametrize('text,expected',[('ستوري',(1080,1920,'1152x2048')),
 ('carousel',(1080,1350,'1024x1280')),('1080x1080',(1080,1080,'1088x1088'))])
def test_image_delivery_size_is_explicit(text,expected):
    from company_images import dimensions
    assert dimensions(text)==expected

def test_image_generation_requires_source_selection_and_authorized_role():
    from company_images import generate
    with pytest.raises(WorkflowError):generate('story','prompt','actor',1,None,'owner')
    with pytest.raises(WorkflowError):generate('story','prompt','actor',1,'new','manager')

def test_workflow_api_ignores_client_tenant_and_actor(client,fake_supabase,monkeypatch):
    import uuid,core,company_workflow_store
    fake_supabase.set_table_default('employees',[{'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setenv('COMPANY_AGENT_PROVIDER','openai')
    monkeypatch.setattr(core,'get_tenant',lambda:None)
    monkeypatch.setattr(core,'_org_for_user',lambda actor:'trusted-org')
    monkeypatch.setattr(company_workflow_store,'worker_status',lambda:{'available':True})
    calls=[]
    def create(*args):
        calls.append(args)
        return {'id':uuid.uuid4(),'status':'queued','cost_usd':0},True
    monkeypatch.setattr(company_workflow_store,'create',create)
    response=client.post('/api/agent/workflows',headers={'Authorization':'Bearer fake-token'},json={
      'instruction':'اكتب مسودة داخلية','request_id':str(uuid.uuid4()),'organization_id':'attacker-org','created_by':'attacker'})
    assert response.status_code==200 and calls[0][:2]==('trusted-org','test-user-id')
    assert response.get_json()['data']['completed'] is False

def test_workflow_api_does_not_queue_when_worker_is_offline(client,fake_supabase,monkeypatch):
    import core,company_workflow_store
    fake_supabase.set_table_default('employees',[{'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setattr(core,'get_tenant',lambda:'trusted-org')
    monkeypatch.setattr(company_workflow_store,'worker_status',lambda:{'available':False})
    monkeypatch.setattr(company_workflow_store,'create',lambda *args:pytest.fail('Dead worker accepted work'))
    response=client.post('/api/agent/workflows',headers={'Authorization':'Bearer fake-token'},json={'instruction':'draft'})
    assert response.status_code==503

def test_workflow_routes_require_login(client):
    assert client.get('/api/agent/workflows').status_code==401

def test_role_context_never_forwards_embedded_credentials():
    from company_context import redact_credentials
    value={'offers':[{'price':1000,'api_key':'secret-value'}],
      'note':'sk-proj-'+('x'*25),'connection':'postgresql://user:password@host/db',
      'nested':{'password':'hidden','approved':True}}
    result=redact_credentials(value)
    assert result['offers']==[{'price':1000}]
    assert result['nested']=={'approved':True}
    assert 'sk-proj-' not in str(result) and 'postgresql://' not in str(result)

def test_signed_agent_html_is_downloaded_without_same_origin_execution(client,tmp_path,monkeypatch):
    import time,uuid,core
    from modules import company_chat as agent_chat
    uid=str(uuid.uuid4());folder=tmp_path/uid;folder.mkdir()
    (folder/'proof_report.html').write_text('<script>alert(1)</script>')
    monkeypatch.setenv('PERSONA_FILE_SECRET','unit-test-file-signing')
    monkeypatch.setattr(agent_chat,'_AGENT_FILES',str(tmp_path))
    monkeypatch.setattr(core,'_ip_rate_ok',lambda *a,**k:True)
    exp=str(int(time.time())+300);sig=agent_chat._file_sig(uid+'/proof_report.html',exp)
    response=client.get(f'/api/agent/persona-file/{uid}/proof_report.html?e={exp}&s={sig}')
    assert response.status_code==200
    assert response.headers['Content-Disposition'].startswith('attachment;')
    assert response.headers['X-Content-Type-Options']=='nosniff'
    assert 'sandbox' in response.headers['Content-Security-Policy']
    assert 'no-store' in response.headers['Cache-Control']

def test_arabic_artifact_name_retains_downloadable_pdf_extension(tmp_path,monkeypatch):
    import uuid
    from urllib.parse import urlsplit
    import company_agent_runtime
    from modules import company_chat as agent_chat
    monkeypatch.setenv('PERSONA_FILE_SECRET','unit-test-file-signing')
    monkeypatch.setattr(agent_chat,'_AGENT_FILES',str(tmp_path))
    monkeypatch.setattr(company_agent_runtime,'session_files',lambda *args:[('file-unique','عقد.pdf','application/pdf',b'%PDF-acceptance')])
    _,_,links=agent_chat._agent_files(str(uuid.uuid4()),{'sid':'resp_test'})
    assert urlsplit(links['عقد.pdf']).path.endswith('.pdf')


def test_explicit_unlimited_policy_is_per_organization_and_still_records_spend(monkeypatch):
    import core
    import company_agent_runtime as runtime
    import rental_access
    settings = {runtime.spend_policy_key('a'): 'unlimited', 'company_agents_daily_usd': 0}
    monkeypatch.setattr(core, 'get_setting', lambda key, default=None, **kw: settings.get(key, default))
    monkeypatch.setattr(core, 'update_setting', lambda key, fn, default=0: settings.update({key: fn(settings.get(key, default))}))
    monkeypatch.setattr(core, 'get_tenant', lambda: 'a')
    monkeypatch.setattr(rental_access, 'enforced', lambda: False)
    assert runtime.daily_cap() is None and runtime.budget_ok()
    adapter._reserve(Decimal('3'))
    assert runtime.spent_today() == 3
    monkeypatch.setattr(core, 'get_tenant', lambda: 'b')
    assert runtime.daily_cap() == 0 and not runtime.budget_ok()
    before = settings.copy()
    with pytest.raises(WorkflowError) as blocked:
        adapter._reserve(Decimal('1'))
    assert blocked.value.status == 429
    assert settings == before


def test_single_company_authenticated_request_resolves_its_own_policy(monkeypatch):
    import core
    import company_agent_runtime as runtime
    from flask import Flask, request
    monkeypatch.setattr(core, 'get_tenant', lambda: None)
    monkeypatch.setattr(core, '_org_for_user', lambda actor: 'saeb' if actor == 'owner-id' else None)
    monkeypatch.setattr(core, 'get_setting', lambda key, **kw: 'unlimited' if key == runtime.spend_policy_key('saeb') else None)
    with Flask(__name__).test_request_context():
        assert not runtime.unlimited_spend()
        request.user_id = 'owner-id'
        assert runtime.unlimited_spend()
