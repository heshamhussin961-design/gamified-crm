"""Opt-in integration, isolated schema rolled back; no provider calls or customer data."""
import os
import uuid
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
import pytest
import psycopg2
from psycopg2 import sql
import company_workflow_store as store
from company_workflows import WorkflowError

pytestmark=pytest.mark.skipif(not os.getenv('COMPANY_WORKFLOW_TEST_DSN'),reason='Isolated PostgreSQL integration requires explicit DSN')


@pytest.fixture
def ledger(monkeypatch):
    conn=psycopg2.connect(os.environ['COMPANY_WORKFLOW_TEST_DSN'])
    namespace='company_test_'+uuid.uuid4().hex
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(namespace)))
            cur.execute(sql.SQL('SET LOCAL search_path TO {},pg_catalog').format(sql.Identifier(namespace)))
            cur.execute('CREATE TABLE organizations(id uuid PRIMARY KEY)')
            cur.execute('CREATE TABLE employees(id uuid PRIMARY KEY,organization_id uuid,role text,is_active boolean)')
            cur.execute('CREATE TABLE app_settings(organization_id uuid,key text,value jsonb,updated_at timestamptz,updated_by uuid,PRIMARY KEY(organization_id,key))')
            cur.execute('CREATE TABLE dev_projects(id uuid PRIMARY KEY,organization_id uuid,name text)')
            cur.execute('CREATE TABLE dev_project_tasks(id uuid PRIMARY KEY,organization_id uuid,title text)')
            cur.execute((Path(__file__).parents[1]/'migrations/2026_11_06_company_agent_workflows.sql').read_text())
            cur.execute((Path(__file__).parents[1]/'migrations/2026_12_27_company_agent_breaks.sql').read_text(encoding='utf8'))
            org,actor,other_org,other_actor=(str(uuid.uuid4()) for _ in range(4))
            cur.execute('INSERT INTO organizations VALUES(%s),(%s)',(org,other_org))
            cur.execute("INSERT INTO employees VALUES(%s,%s,'owner',true),(%s,%s,'owner',true)",(actor,org,other_actor,other_org))
        @contextmanager
        def isolated():yield conn
        monkeypatch.setattr(store,'connection',isolated)
        yield org,actor,other_org,other_actor,conn
    finally:
        conn.rollback();conn.close()

def test_idempotency_tenant_fence_and_cancelled_usage(ledger):
    org,actor,other_org,other_actor,_=ledger
    request=str(uuid.uuid4())
    first,created=store.create(org,actor,request,'draft',Decimal('.8'))
    same,created_again=store.create(org,actor,request,'draft',Decimal('.8'))
    assert created and not created_again and same['id']==first['id']
    with pytest.raises(WorkflowError):store.create(org,actor,request,'changed',Decimal('.8'))
    with pytest.raises(WorkflowError):store.get(other_org,other_actor,str(first['id']))
    job=store.claim();assert job['id']==first['id']
    assert store.cancel(org,actor,str(first['id']))
    store.charge(job,'planning',Decimal('.02'))
    store.charge(job,'planning',Decimal('.02'))
    result=store.get(org,actor,str(first['id']))
    assert result['status']=='cancelled' and result['cost_usd']==Decimal('.02')
    with pytest.raises(WorkflowError):store.save_plan(job,{'steps':[]},0)

def test_review_count_matches_waiting_steps_in_the_same_company(ledger):
    org, actor, other, outsider, conn = ledger
    job, _ = store.create(org, actor, str(uuid.uuid4()), 'follow up', Decimal('0.5'))
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET status='blocked' WHERE id=%s", (job['id'],))
        cur.execute("""INSERT INTO company_agent_steps
            (organization_id, workflow_id, step_key, agent, title, instruction)
            VALUES (%s,%s,'report','hana','Report','Prepare report')""", (org, job['id']))
        cur.execute("INSERT INTO company_agent_worker_state(worker_key) VALUES('internal-team')")
    state = store.operations(org, actor)
    assert state['available'] and state['last_seen']
    assert state['blocked'] == 1 and state['waiting'] == 1 and state['needs_review'] == 0
    assert store.listing(org, actor, history=True)[0]['waiting_steps'] == state['waiting']
    assert store.operations(other, outsider)['waiting'] == 0
    with pytest.raises(WorkflowError):
        store.operations(org, outsider)


def test_step_receipts_ticket_and_lease_fencing(ledger):
    org,actor,_,_,_=ledger
    store.create(org,actor,str(uuid.uuid4()),'support',Decimal('.8'))
    job=store.claim()
    plan={'title':'Support','steps':[{'id':'support','agent':'noor','title':'Ticket','instruction':'Grounded escalation','depends_on':[],'deliverable':'ticket'}]}
    store.save_plan(job,plan,0)
    store.start_step(job,'support')
    with pytest.raises(WorkflowError):store.start_step(job,'support')
    ticket=store.open_ticket(job,'support','Issue','Actual issue')
    again=store.open_ticket(job,'support','Issue','Actual issue')
    assert ticket['id']==again['id']
    wrong={**job,'lease_token':str(uuid.uuid4())}
    assert not store.heartbeat(wrong)
    with pytest.raises(WorkflowError):store.finish_step(wrong,'support',{},0,{})
    store.finish_step(job,'support',{'ticket':ticket},Decimal('.01'),{})
    store.finish(job,'succeeded',result={'ticket':ticket})
    assert store.get(org,actor,str(job['id']))['steps'][0]['status']=='succeeded'

def test_expiry_keeps_partial_and_cost_but_stops_running_step(ledger):
    org, actor, _, _, conn = ledger
    store.create(org, actor, str(uuid.uuid4()), 'support', Decimal('.8'))
    job = store.claim()
    store.save_plan(job, {'title': 'Support', 'steps': [
        {'id': 'support', 'agent': 'noor', 'title': 'Ticket', 'instruction': 'Review',
         'depends_on': [], 'deliverable': 'ticket'}]}, 0)
    store.start_step(job, 'support')
    store.charge(job, 'support', Decimal('.01'))
    store.record_partial(job, 'support', 'Synthetic reply', {'state': 'ok'}, Decimal('.01'), {})
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET lease_until=now()-interval '1 minute' WHERE id=%s", (job['id'],))
    assert store.claim() is None and store.claim() is None
    row = store.get(org, actor, str(job['id']))
    step, = row['steps']
    assert row['status'] == step['status'] == 'needs_review'
    assert step['error'] and step['output']['partial'] and step['output']['reply'] == 'Synthetic reply'
    assert row['cost_usd'] == step['cost_usd'] == Decimal('.01')
    assert sum(v['kind'] == 'lease_expired' for v in row['events']) == 1
    with pytest.raises(WorkflowError):
        store.finish_step(job, 'support', {}, Decimal('.01'), {})


def test_expired_paid_run_never_requeued(ledger):
    org,actor,_,_,conn=ledger
    store.create(org,actor,str(uuid.uuid4()),'draft',Decimal('.8'))
    job=store.claim()
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET lease_until=now()-interval '1 minute' WHERE id=%s",(job['id'],))
    assert store.claim() is None
    assert store.get(org,actor,str(job['id']))['status']=='needs_review'

@pytest.mark.parametrize("budget", [Decimal(".8"), None])
def test_eleven_roles_handoff_results_through_durable_worker(ledger,monkeypatch,budget):
    import json
    import company_workflow_runner as runner
    from company_workflows import AGENTS
    org,actor,_,_,conn=ledger
    if budget is None:
        with conn.cursor() as cur:
            cur.execute((Path(__file__).parents[1]/'migrations/2026_12_11_company_agent_optional_budget.sql').read_text())
    keys=[key for key in AGENTS if key!='barq']
    steps=[{'id':key,'agent':key,'title':key,'instruction':'Return grounded internal result for '+key,
      'depends_on':keys[max(0,index-1):index],'deliverable':'ticket' if key=='noor' else 'text'} for index,key in enumerate(keys)]
    steps.append({'id':'final','agent':'barq','title':'Review','instruction':'Verify all team results','depends_on':keys,'deliverable':'text'})
    calls=[]
    def provider(name,text,session,attachments=None):
        calls.append((name,text))
        if len(calls)==1:return json.dumps({'title':'Eleven-role internal run','steps':steps,'human_actions':[]}),Decimal('.01'),{'state':'ok'}
        if name=='Noor':
            assert session['response_schema']['required']==['title','description']
            return json.dumps({'title':'Exact support title','description':'Response within 24 hours, not resolution.'}),Decimal('.01'),{'state':'ok'}
        if name=='Salma':
            return 'Verified result from Salma',Decimal('.01'),{'state':'ok','response_id':'resp_private',
                'catalogue_reads':[{'facts':{'source_id':'4191','handover_date':'2027-10-31'},
                'source_excerpt':'expected_completion_date: 2026-12-15','status':'read'}]}
        return 'Verified result from '+name,Decimal('.01'),{'state':'ok'}
    monkeypatch.setattr(runner,'context_block',lambda persona,role:'Synthetic company context')
    monkeypatch.setattr(runner.company_agent_runtime,'budget_ok',lambda:True)
    store.create(org,actor,str(uuid.uuid4()),'Execute synthetic company task',budget)
    job=store.claim();runner.run_job(job,run=provider)
    result=store.get(org,actor,str(job['id']))
    assert result['status']=='succeeded'
    assert len(calls)==12 and len(result['steps'])==11
    assert result['cost_usd']==Decimal('.12')
    assert 'Verified result from Yusuf' in calls[2][1]
    assert 'Verified result from Farah' in calls[-1][1]
    assert result['result']['outputs']['noor']['ticket']['id']
    assert result['result']['outputs']['noor']['ticket']['title']=='Exact support title'
    assert 'تم فتح التذكرة الداخلية' in result['result']['outputs']['noor']['reply']
    assert 'Exact support title' in calls[-1][1]
    assert result['result']['external_actions_executed'] is False
    assert '2027-10-31' in calls[-1][1] and '2026-12-15' in calls[-1][1]
    farah_text=next(text for name,text in calls if name=='Farah')
    assert '2027-10-31' in farah_text and 'Verified result from Yusuf' in farah_text
    import re
    if budget is None:
        assert all('enforced task budget is' not in text for _,text in calls)
    else:
        assert Decimal(re.search(r'enforced task budget is ([0-9.]+) USD',farah_text).group(1))==Decimal('.8')
    assert 'resp_private' not in calls[-1][1] and '"cost_usd"' not in calls[-1][1]
    receipt=result['result']['outputs']['salma']['provider_receipt']
    assert receipt['response_id']=='resp_private' and receipt['timezone']=='Asia/Dubai'
    assert receipt['observed_at_local'].endswith('+04:00')

def test_final_coordinator_receives_post_transfer_file_confirmation(ledger,monkeypatch):
    import json
    import company_workflow_runner as runner
    org,actor,_,_,_=ledger
    steps=[{'id':'file','agent':'dareen','title':'Policy file','instruction':'Create a real file','depends_on':[],'deliverable':'file'},
           {'id':'final','agent':'barq','title':'Delivery','instruction':'Review actual file','depends_on':['file'],'deliverable':'text'}]
    artifact={'name':'policy.txt','url':'https://example.invalid/private-policy','bytes':78,'sha256':'saved','text':'Response within 24 hours'}
    monkeypatch.setattr(runner,'collect_artifacts',lambda *a,**k:([artifact],'\nhttps://example.invalid/private-policy',{}))
    monkeypatch.setattr(runner,'context_block',lambda *a:'Synthetic context')
    monkeypatch.setattr(runner.company_agent_runtime,'budget_ok',lambda:True)
    calls=[]
    def provider(name,text,session,attachments=None):
        calls.append(text)
        if len(calls)==1:return json.dumps({'title':'File delivery','steps':steps,'human_actions':[]}),Decimal('.01'),{'state':'ok'}
        if len(calls)==2:
            session['sid']='synthetic-provider-session'
            return 'File is still in provider scratch storage; no server receipt yet',Decimal('.01'),{'state':'ok'}
        assert 'تم حفظ 1 ملف' in text and 'Response within 24 hours' in text
        assert 'no server receipt yet' not in text
        return 'Verified saved file',Decimal('.01'),{'state':'ok'}
    store.create(org,actor,str(uuid.uuid4()),'Create a policy file',Decimal('.8'))
    job=store.claim();runner.run_job(job,run=provider)
    result=store.get(org,actor,str(job['id']))
    assert result['status']=='succeeded'
    assert result['result']['outputs']['file']['artifacts']==[artifact]

def test_chat_retry_is_creator_tenant_and_full_request_bound(ledger,monkeypatch):
    from flask import Flask
    import company_chat_handoff as handoff
    from modules import company_agents
    org,actor,other_org,other_actor,_=ledger
    rid=str(uuid.uuid4());body={'message':'خلي محمود يحسب','request_id':rid,'budget_usd':1}
    context={'agent':'dareen','targets':['mahmoud'],'owner_request':body['message'],'request_fingerprint':handoff.request_fingerprint(body)}
    job,_=store.create(org,actor,rid,body['message'],Decimal(1),{'chat_origin':context})
    monkeypatch.setattr(company_agents,'identity',lambda:(org,actor))
    app=Flask(__name__)
    with app.test_request_context(json=body):
        assert handoff.existing('dareen',rid)['workflow_id']==str(job['id'])
        with pytest.raises(WorkflowError):handoff.existing('yusuf',rid)
    with app.test_request_context(json={**body,'budget_usd':2}), pytest.raises(WorkflowError):
        handoff.existing('dareen',rid)
    monkeypatch.setattr(company_agents,'identity',lambda:(other_org,other_actor))
    with app.test_request_context(json=body):assert handoff.existing('dareen',rid) is None

def test_chat_handoff_blocks_a_plan_that_omits_requested_colleague(ledger,monkeypatch):
    import json
    import company_workflow_runner as runner
    org,actor,_,_,_=ledger
    monkeypatch.setattr(runner,'context_block',lambda *a:'Synthetic context')
    monkeypatch.setattr(runner.company_agent_runtime,'budget_ok',lambda:True)
    store.create(org,actor,str(uuid.uuid4()),'Ask Mahmoud to calculate',Decimal('.8'),
      {'chat_origin':{'agent':'dareen','targets':['mahmoud'],'owner_request':'خلي محمود يحسب'}})
    def provider(name,text,session,attachments=None):
        return json.dumps({'title':'Missing colleague','steps':[{'id':'final','agent':'barq','title':'Claim','instruction':'Just say done','depends_on':[],'deliverable':'text'}],'human_actions':[]}),Decimal('.01'),{'state':'ok'}
    job=store.claim();runner.run_job(job,run=provider)
    result=store.get(org,actor,str(job['id']))
    assert result['status']=='blocked' and 'الزملاء المطلوبين' in result['error'] and not result['steps']


def _break(conn, org, actor, agent):
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO company_agent_breaks (organization_id,agent,minutes,started_at,requested_by)
                       VALUES(%s,%s,15,now(),%s)""", (org, agent, actor))


def test_held_job_does_not_block_queue_or_other_company(ledger):
    org, actor, other_org, other_actor, conn = ledger
    _break(conn, org, actor, 'salma')
    inputs = {'chat_origin': {'agent': 'yusuf', 'targets': ['salma']}}
    first, _ = store.create(org, actor, str(uuid.uuid4()), 'Research', Decimal('.8'), inputs)
    second, _ = store.create(other_org, other_actor, str(uuid.uuid4()), 'Research', Decimal('.8'), inputs)
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET created_at=now()-interval '1 hour' WHERE id=%s", (first['id'],))
    assert store.claim()['id'] == second['id']
    assert store.claim() is None
    assert store.get(org, actor, first['id'])['status'] == 'queued'
    assert store.cancel(org, actor, first['id'])


@pytest.mark.parametrize('pause_at', ['planning', 'first_step'])
def test_worker_parks_and_resumes_without_replaying_paid_calls(ledger, monkeypatch, pause_at):
    import json
    import company_workflow_runner as runner
    org, actor, _, _, conn = ledger
    monkeypatch.setattr(runner, 'context_block', lambda *_: 'Synthetic context')
    monkeypatch.setattr(runner.company_agent_runtime, 'budget_ok', lambda: True)
    steps = [{'id': 'research', 'agent': 'salma', 'title': 'Research', 'instruction': 'Research',
              'depends_on': [], 'deliverable': 'text'},
             {'id': 'final', 'agent': 'barq', 'title': 'Review', 'instruction': 'Summarize',
              'depends_on': ['research'], 'deliverable': 'text'}]
    calls = []

    def provider(name, text, session, attachments=None):
        calls.append((name, text, Decimal(session['request_budget_usd'])))
        if len(calls) == 1:
            if pause_at == 'planning':
                _break(conn, org, actor, 'salma')
            return json.dumps({'title': 'Test', 'steps': steps, 'human_actions': []}), Decimal('.01'), {'state': 'ok'}
        if name == 'Salma' and pause_at == 'first_step':
            _break(conn, org, actor, 'barq')
        return 'Verified result from ' + name, Decimal('.01'), {'state': 'ok'}

    store.create(org, actor, str(uuid.uuid4()), 'Run team', Decimal('.8'))
    job = store.claim()
    runner.run_job(job, run=provider)
    paused = store.get(org, actor, job['id'])
    assert paused['status'] == 'queued' and paused['lease_until'] is None
    assert paused['cost_usd'] == (Decimal('.01') if pause_at == 'planning' else Decimal('.02'))
    assert not store.heartbeat(job)
    assert store.claim() is None
    with conn.cursor() as cur:
        cur.execute("DELETE FROM company_agent_breaks WHERE organization_id=%s", (org,))
    resumed = store.claim()
    assert resumed['lease_token'] != job['lease_token']
    runner.run_job(resumed, run=provider)
    finished = store.get(org, actor, job['id'])
    assert finished['status'] == 'succeeded'
    assert [name for name, _, _ in calls] == ['Barq', 'Salma', 'Barq']
    assert 'Verified result from Salma' in calls[-1][1]
    assert calls[-1][2] == Decimal('.78')
    assert finished['cost_usd'] == Decimal('.03')
    assert [e['kind'] for e in finished['events']].count('paused_for_break') == 1


def test_expired_worker_cannot_revive_before_reviewer_claims(ledger):
    org, actor, _, _, conn = ledger
    store.create(org, actor, str(uuid.uuid4()), 'late', Decimal('.8'))
    job = store.claim()
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET lease_until=now()-interval '1 second' WHERE id=%s", (job['id'],))
    assert not store.heartbeat(job)
    with pytest.raises(WorkflowError) as late:
        store.finish(job, 'succeeded', result={'reply': 'late'})
    assert late.value.status == 409
    assert store.claim() is None
    assert store.get(org, actor, job['id'])['status'] == 'needs_review'


@pytest.mark.parametrize('fn,kind,field', [
    (store.charge, 'usage', 'cost_usd'),
    (store.uncertain_usage, 'usage_uncertain', 'uncertain_reserved_usd'),
])
def test_usage_reference_replay_and_amount_conflict(ledger, fn, kind, field):
    org, actor, *_ = ledger
    store.create(org, actor, str(uuid.uuid4()), 'single usage', Decimal('.8'))
    job = store.claim()
    for _ in range(2):
        fn(job, 'planning', Decimal('.017'))
    with pytest.raises(WorkflowError) as conflict:
        fn(job, 'planning', Decimal('.031'))
    assert conflict.value.status == 409
    entry = store.get(org, actor, job['id'])
    assert entry[field] == Decimal('.017')
    assert sum(e['kind'] == kind for e in entry['events']) == 1


@pytest.mark.parametrize('sender,peer',[('yusuf','dareen'),('barq','salma'),('mahmoud','barq')])
def test_explicit_two_way_text_round_trip_and_public_metadata(ledger,monkeypatch,sender,peer):
    import company_workflow_runner as runner
    import company_chat_handoff as chat
    from modules import company_agents
    from flask import Flask

    org,actor,other_org,other_actor,_=ledger
    monkeypatch.setattr(company_agents,'identity',lambda:(org,actor))
    monkeypatch.setattr(store,'worker_status',lambda:{'available':True})
    monkeypatch.setattr(runner,'context_block',lambda *a:'')
    monkeypatch.setattr(runner.company_agent_runtime,'budget_ok',lambda:True)
    rid=str(uuid.uuid4())
    body={'message':'راجع المسودة','persona':sender,'request_id':rid,'direct_target':peer}
    with Flask(__name__).test_request_context(json=body):
        receipt=chat.dispatch(sender,dict(targets=[peer],instruction=body['message'],new_image=False))
        assert chat.existing(sender,rid)['workflow_id']==receipt['workflow_id']
    with Flask(__name__).test_request_context(json={**body,'direct_target':'mirna'}):
        with pytest.raises(WorkflowError) as exc:chat.existing(sender,rid)
        assert exc.value.status==409
    wid=receipt['workflow_id']
    assert store.get(org,actor,wid)['chat_origin']=={'agent':sender,'targets':[peer]}
    with pytest.raises(WorkflowError):store.get(other_org,other_actor,wid)
    job=store.claim()
    calls=[]
    def receive(name,text,session,attachments):
        import json
        i=len(calls)
        snapshot=store.get(org,actor,wid)['steps']
        assert [r['step_key'] for r in snapshot]==['request','draft','review','final']
        assert [r['status'] for r in snapshot]==['succeeded']*i+['running']+['waiting']*(3-i)
        assert 'response_schema' not in session and not attachments
        assert name==[sender,peer,sender,'barq'][i].title()
        deps=json.loads(text.split('<colleague_outputs_data>')[1].split('</colleague_outputs_data>')[0])
        assert list(deps)==['request','draft','review'][:i]
        assert [row['reply'] for row in deps.values()]==calls
        calls.append('reply-'+str(i))
        return calls[-1], Decimal('0.01'), {'state':'ok'}
    runner.run_job(job,run=receive)
    row=store.get(org,actor,wid)
    assert row['status']=='succeeded' and row['result']['summary']=='reply-3'
    assert [step['output']['reply'] for step in row['steps']]==calls and len(calls)==4
    assert row['cost_usd']==Decimal('0.04') and not row['result']['external_actions_executed']
    assert not {'inputs','fingerprint','lease_token'} & row.keys()
    assert set(row['chat_origin'])=={'agent','targets'}
    assert not store.claim()


def test_office_shows_authorized_assignment_from_queue_to_completion(ledger):
    org,actor,other_org,other_actor,conn = ledger
    with conn.cursor() as cur:
        cur.execute((Path(__file__).parents[1]/'migrations/2026_12_11_company_agent_optional_budget.sql').read_text())
    job,_ = store.create(org,actor,str(uuid.uuid4()),'calculate',None,{'chat_origin':{'targets':['hana']}})
    assert store.office(org,actor) == [dict(agent='hana',id=job['id'],title='calculate',status='queued')]
    assert store.office(other_org,other_actor) == []
    with conn.cursor() as cur:
        cur.execute("UPDATE company_agent_workflows SET status='succeeded' WHERE id=%s",(job['id'],))
        cur.execute("""INSERT INTO company_agent_steps
            (organization_id, workflow_id, step_key, agent, title, instruction, deliverable, status)
            VALUES (%s,%s,'rate','hana','Conversion','calculate','text','succeeded')""",(org,job['id']))
    assert store.office(org,actor) == [dict(agent='hana',id=job['id'],title='Conversion',status='succeeded')]
    with conn.cursor() as cur:
        cur.execute("UPDATE employees SET role='accountant' WHERE id=%s",(actor,))
    assert store.office(org,actor) == []
