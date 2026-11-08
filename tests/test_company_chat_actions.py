"""Chat account requests do real authorized work without leaking secrets or replaying it."""
import json
import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import core
import company_chat_actions as actions
from company_workflows import WorkflowError, AGENTS


@pytest.mark.parametrize('question', ['اعمل حساب باسم أحمد', 'خلي يوسف يعمل حساب موظف', 'اعملي اكونت لموظف جديد', 'create employee account', 'افتح نموذج إنشاء حساب موظف'])
def test_new_account_request_is_available_from_chat(question):
    assert actions.account_intent(question)


@pytest.mark.parametrize('question', ['افتح حساب بنكي', 'اعمل حساب العمولة', 'ابحث عن شركة عقارات'])
def test_other_work_is_not_replaced_by_account_form(question):
    assert not actions.account_intent(question)


@pytest.mark.parametrize('label', ['الباسورد', 'باسوورد', 'كلمة المرور', 'كلمة السر', 'password', 'passwd', 'pwd'])
def test_password_and_multiline_tail_never_reach_model_or_history(label):
    raw='اعمل حساب باسم أحمد وإيميل ahmed@example.test '+label+' "synthetic secret\nwith spaces"'
    cleaned=actions.clean_question(raw)
    assert 'synthetic' not in cleaned and 'with spaces' not in cleaned
    assert actions.defaults_from_text(raw)['email']=='ahmed@example.test'


def test_defaults_never_infer_privileged_roles_or_invent_email():
    defaults=actions.defaults_from_text('اعمل حساب باسم أحمد علي، خليه مالك')
    assert defaults=={'full_name':'أحمد علي','role':'sales_agent'}


def payload(**changes):
    return {'full_name':'Synthetic Person','email':'person@example.test','role':'sales_agent','password':'synthetic-value-42',**changes}


@pytest.mark.parametrize('changes', [{'role':'owner'},{'organization_id':str(uuid.uuid4())},{'email':'bad'},{'password':'short'},{'full_name':''},{'role':None}])
def test_invalid_or_privilege_escalating_fields_are_rejected_before_auth(changes):
    with pytest.raises(WorkflowError): actions.validated_payload(payload(**changes),'manager')


@pytest.mark.parametrize('role,grant', [('owner','owner'),('admin','admin'),('manager','accountant')])
def test_supported_grants_use_canonical_role_matrix(role,grant):
    assert actions.validated_payload(payload(role=grant),role)['role']==grant


def test_accountant_has_no_account_creation_authority():
    with pytest.raises(WorkflowError): actions.validated_payload(payload(),'accountant')


@pytest.fixture
def chat_actions_api(client,fake_supabase,monkeypatch):
    import company_chat_store as store
    from modules import company_chat
    org,actor=str(uuid.uuid4()),str(uuid.uuid4())
    fake_supabase.set_table_default('employees',[{'id':'test-user-id','role':'owner','is_active':True}])
    monkeypatch.setattr(company_chat,'_identity',lambda persona:(org,actor,'owner'))
    saved=[];prepared=[]
    @contextmanager
    def claim(*args):yield None
    monkeypatch.setattr(store,'claim',claim)
    monkeypatch.setattr(store,'complete',lambda *args:saved.append(args))
    monkeypatch.setattr(actions,'prepare',lambda *args:prepared.append(args) or {'reply':'form prepared','action':{'id':args[3],'kind':'employee_create','status':'draft'},'cost_usd':0})
    monkeypatch.setattr(__import__('company_agent_runtime'),'run',lambda *a,**kw:pytest.fail('Password/account intent reached model'))
    return client,saved,prepared


@pytest.mark.parametrize('persona',sorted(AGENTS))
def test_all_eleven_chats_open_real_form_without_paid_call(chat_actions_api,persona):
    client,saved,prepared=chat_actions_api
    r=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':persona,'message':'اعمل حساب باسم أحمد، إيميل ahmed@example.test، الباسورد synthetic-value-42','request_id':str(uuid.uuid4())})
    assert r.status_code==200 and r.json['data']['action']['kind']=='employee_create'
    assert prepared[0][2]==persona and prepared[0][4]['email']=='ahmed@example.test'
    assert 'synthetic-value' not in json.dumps(saved,ensure_ascii=False)
    assert 'synthetic-value' not in json.dumps(prepared,ensure_ascii=False)


def test_secret_only_message_never_calls_model(chat_actions_api):
    client,saved,prepared=chat_actions_api
    r=client.post('/api/agent/persona-chat',headers={'Authorization':'Bearer fake-token'},json={'persona':'yusuf','message':'password synthetic-value-42','request_id':str(uuid.uuid4())})
    assert r.status_code==200 and not prepared
    assert 'synthetic-value' not in json.dumps(saved)


def test_model_tool_cannot_supply_password_or_pick_execution_url():
    schema=actions.tool()['parameters']
    assert schema['additionalProperties'] is False
    assert set(schema['properties'])=={'full_name','email','phone','title'}


def test_typed_model_form_returns_server_receipt_and_resolves_next_turn(monkeypatch):
    from tests.test_company_chat_handoff import setup_adapter,response
    first=response([{'type':'function_call','name':'prepare_employee_account','call_id':'account-call','arguments':json.dumps({'full_name':'Test','email':'test@example.test','phone':'','title':''})}])
    second=response([{'type':'message','content':[{'type':'output_text','text':'Next answer'}]}])
    adapter,calls=setup_adapter(monkeypatch,[first,second])
    form={'reply':'form ready','action':{'id':'server-id','status':'draft'}}
    monkeypatch.setattr(actions,'from_tool',lambda session,args:form)
    session={'enable_account_form':True,'chat_persona':'noor','chat_request_id':str(uuid.uuid4())}
    assert adapter.run('Noor','New employee',session=session)[0]=='form ready'
    assert session['action_receipt']==form
    assert len(calls[0]['tools'])==1 and calls[0]['tools'][0]['name']=='prepare_employee_account'
    assert adapter.run('Noor','Thanks',session=session)[0]=='Next answer'
    assert calls[1]['input'][0]['call_id']=='account-call'
    assert 'action_receipt' not in session


class Cursor:
    def __init__(self,row):self.row=row;self.calls=[]
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def execute(self,sql,params=None):
        self.calls.append((sql,params))
        if "SET status='running'" in sql:self.row={**self.row,'status':'running'}
        if 'SET status=%s' in sql:self.row={**self.row,'status':params[0],'result':params[1].adapted}
    def fetchone(self):return self.row.copy() if self.row else None


@pytest.fixture
def execution(client,monkeypatch):
    import app
    org,actor,rid=(str(uuid.uuid4()) for _ in range(3))
    q=Cursor({'id':rid,'persona':'yusuf','kind':'employee_create','defaults':{},'status':'draft','result':None})
    @contextmanager
    def connect():yield SimpleNamespace(cursor=lambda **kw:q)
    monkeypatch.setattr(actions,'connection',connect)
    monkeypatch.setattr(actions,'actor_role',lambda *args:'owner')
    with app.app.app_context():
        response=core.success_response({'id':str(uuid.uuid4()),'full_name':'Synthetic Person','email':'person@example.test','role':'sales_agent'},'created',201)
    service=Mock(return_value=response)
    monkeypatch.setattr(app,'create_employee_record',service)
    with app.app.app_context():
        yield org,actor,rid,q,service


def test_success_is_one_shot_and_receipt_never_contains_password(execution):
    org,actor,rid,q,service=execution
    first=actions.execute(org,actor,rid,payload())
    assert first['status']=='succeeded'
    second=actions.execute(org,actor,rid,payload(email='other@example.test'))
    assert second['replayed'] and second['result']==first['result']
    assert service.call_count==1
    assert 'synthetic-value-42' not in str(q.calls)
    assert 'password' not in json.dumps(first)


def test_unknown_result_is_not_repeated(execution):
    org,actor,rid,q,service=execution
    service.side_effect=TimeoutError('synthetic-value-42')
    assert actions.execute(org,actor,rid,payload())['status']=='needs_review'
    assert actions.execute(org,actor,rid,payload())['replayed']
    assert service.call_count==1 and 'synthetic-value-42' not in str(q.calls)


def test_foreign_actor_lookup_never_creates_account(execution):
    org,actor,rid,q,service=execution;q.row=None
    with pytest.raises(WorkflowError):actions.execute(org,actor,rid,payload())
    service.assert_not_called()


def test_invalid_payload_keeps_draft_without_auth_side_effect(execution):
    org,actor,rid,q,service=execution
    with pytest.raises(WorkflowError):actions.execute(org,actor,rid,payload(password='bad'))
    service.assert_not_called();assert q.row['status']=='draft'
