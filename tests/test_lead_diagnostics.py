"""Failures must be identifiable without recording raw exception or customer data."""
import io
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import openpyxl
import pytest
from postgrest import SyncRequestBuilder

import lead_watchdog

AUTH = {'Authorization': 'Bearer test.e30.test'}
PRIVATE = 'private-diagnostic-value'


@pytest.fixture
def diagnostic(caplog):
    def check(operation):
        records = [r for r in caplog.records if operation in r.getMessage()]
        assert len(records) == 1, caplog.text
        assert not records[0].exc_info
        assert PRIVATE not in caplog.text

    return check


@pytest.fixture
def fail_read(monkeypatch, fake_supabase):
    from modules import leads

    def configure(table_name, occurrence=1):
        count = 0

        def table(name):
            nonlocal count
            if name == table_name:
                count += 1
                if count == occurrence:
                    raise RuntimeError(PRIVATE)
            return fake_supabase.table(name)

        monkeypatch.setattr(leads, 'db', SimpleNamespace(table=table, rpc=fake_supabase.rpc))

    return configure


@pytest.mark.parametrize(('method', 'path', 'body', 'operation'), [
    ('PATCH', 'one/status', {'status': 'new'}, 'leads.status.role'),
    ('PATCH', 'one/followup', {'days': 1}, 'leads.followup.role'),
    ('POST', 'my-transfer', {'lead_ids': ['one']}, 'leads.transfer.role'),
])
def test_role_failure_cannot_grant_access_to_another_agent_lead(
        client, fake_supabase, fail_read, diagnostic, method, path, body, operation):
    fake_supabase.set_table_default('leads', [{'id': 'one', 'assigned_to': 'other', 'status': 'new'}])
    fail_read('employees')
    response = client.open('/api/leads/' + path, method=method, headers=AUTH, json=body)
    assert response.status_code == 403
    # Request authentication can still touch the employee's last_seen_at.
    assert not [r for r in fake_supabase.calls() if r['op'] == 'update'
                and r['filters'].get('id') != 'test-user-id']
    diagnostic(operation)


def test_bulk_assignment_stops_if_the_capacity_guard_cannot_read_staff(
        client, admin_supabase, fail_read, monkeypatch, diagnostic):
    monkeypatch.delenv('LEAD_BATCHES_ENABLED', raising=False)
    fail_read('employees')
    response = client.post('/api/leads/bulk-assign', headers=AUTH, json={'limit': 500})
    assert response.status_code == 503
    assert not [r for r in admin_supabase.rpc_calls() if r['name'] == 'distribute_leads_to_agents']
    assert PRIVATE not in response.get_data(as_text=True)
    diagnostic('leads.bulk_assign.capacity')


def test_contact_lookup_failure_never_exposes_data(client, admin_supabase, fail_read, diagnostic):
    fail_read('leads')
    response = client.get('/api/leads/one/contact', headers=AUTH)
    assert response.status_code == 404
    assert PRIVATE not in response.get_data(as_text=True)
    diagnostic('leads.contact.lookup')


def test_sweep_auth_failure_denies_access(client, fake_supabase, monkeypatch, diagnostic):
    monkeypatch.setattr(fake_supabase.auth, 'get_user', Mock(side_effect=RuntimeError(PRIVATE)))
    response = client.post('/api/leads/followup-sweep')
    assert response.status_code == 403
    diagnostic('leads.sweep.auth')


@pytest.mark.parametrize('activity_failure', [True, False])
def test_sweep_keeps_unknown_activity_and_missing_audit_name_distinct(
        client, fake_supabase, monkeypatch, fail_read, diagnostic, activity_failure):
    from modules import leads

    monkeypatch.setenv('CRON_SECRET', PRIVATE)
    notify = Mock()
    monkeypatch.setattr(leads, 'notify_lead_assigned', notify)
    fake_supabase.set_table_default('employees', [{'id': 'new', 'full_name': 'New rep'}])
    fake_supabase.set_table_default('leads', [{'id': 'one', 'assigned_to': 'old', 'name': PRIVATE}])
    if activity_failure:
        fail_read('actions_log')
    else:
        fail_read('employees', occurrence=2)
    response = client.post('/api/leads/followup-sweep', headers={'X-Cron-Secret': PRIVATE})
    assert response.status_code == 200
    result = response.get_json()['data']['reassigned']
    if activity_failure:
        assert result == []
        notify.assert_not_called()
        diagnostic('leads.sweep.activity')
    else:
        assert result[0]['from'] == '—'
        notify.assert_called_once()
        diagnostic('leads.sweep.audit_name')


def test_import_reports_failure_without_echoing_database_errors(
        client, admin_supabase, monkeypatch, diagnostic):
    from modules import leads

    workbook = openpyxl.Workbook()
    workbook.active.append(['Name'])
    for _ in range(12):
        workbook.active.append([PRIVATE])
    source = io.BytesIO()
    workbook.save(source)
    source.seek(0)
    monkeypatch.setattr(leads, 'upsert_lead', Mock(side_effect=RuntimeError(PRIVATE)))
    response = client.post('/api/leads/import', headers=AUTH, data={'file': (source, 'input.xlsx')})
    assert response.status_code == 200
    result = response.get_json()['data']
    assert result['created'] == 0 and len(result['errors']) == 10
    assert '12' in response.get_json()['message']
    assert PRIVATE not in response.get_data(as_text=True)
    diagnostic('leads.import.upsert')


def test_invalid_watchdog_threshold_uses_default_without_logging_value(monkeypatch, diagnostic):
    monkeypatch.setenv('WATCHDOG_IDLE_DAYS', PRIVATE)
    assert lead_watchdog._num('WATCHDOG_IDLE_DAYS', 3) == 3
    diagnostic('lead_watchdog.threshold')


@pytest.mark.parametrize('timestamp', [PRIVATE, '2001-01-01T10:00:00+' + PRIVATE])
def test_invalid_assignment_time_does_not_reclaim_a_lead(fake_supabase, diagnostic, timestamp):
    fake_supabase.set_table_default('leads', [{'id': 'one', 'assigned_to': 'rep', 'assigned_at': timestamp}])
    assert lead_watchdog.reclaim_untouched_leads(fake_supabase, days=7) == []
    assert not [r for r in fake_supabase.calls() if r['op'] == 'update']
    diagnostic('lead_watchdog.timestamp')


@pytest.mark.parametrize(('status', 'answered'), [
    ('failed', False), ('skipped', False), ('unknown', False),
    ('sent', True), ('delivered', True), ('read', True), (None, True),
])
def test_scoring_and_alerts_agree_on_outbound_contact(fake_supabase, monkeypatch, status, answered):
    from modules import leads

    lead = {'id': 'one', 'assigned_to': 'rep', 'status': 'new'}
    past = datetime.utcnow() - timedelta(days=1)
    fake_supabase.set_table_default('leads', [lead])
    fake_supabase.set_table_default('whatsapp_messages', [
        {'lead_id': 'one', 'direction': 'outbound', 'wa_status': status,
         'created_at': (past + timedelta(hours=1)).isoformat()},
        {'lead_id': 'one', 'direction': 'inbound', 'created_at': past.isoformat()},
    ])
    features = Mock(wraps=leads.ml_scoring.extract_features)
    monkeypatch.setattr(leads.ml_scoring, 'extract_features', features)
    assert leads.score_lead_ml('one') is not None
    features.assert_called_once_with(lead, 1, int(answered))
    alerts = lead_watchdog.find_unanswered_customers(fake_supabase)
    assert [a['lead_id'] for a in alerts] == ([] if answered else ['one'])


def test_message_queries_fetch_status_and_filter_failures_before_the_watchdog_limit(
        fake_supabase, monkeypatch):
    from modules import leads

    queries = []

    def respond(request):
        queries.append(request.url.params)
        return httpx.Response(200, json=[])

    fake_supabase.set_table_default('leads', [{'id': 'one', 'status': 'new'}])
    with httpx.Client(transport=httpx.MockTransport(respond), base_url='https://db.invalid') as client:
        def table(name):
            if name == 'whatsapp_messages':
                return SyncRequestBuilder(client, '/whatsapp_messages')
            return fake_supabase.table(name)

        db = SimpleNamespace(table=table)
        monkeypatch.setattr(leads, 'db', db)
        assert leads.score_lead_ml('one') is not None
        assert lead_watchdog.find_unanswered_customers(db) == []
    scoring, alerts = queries
    for query in queries:
        assert {'direction', 'wa_status'} <= set(query['select'].split(','))
    assert scoring['lead_id'] == 'eq.one'
    assert alerts['limit'] == '2000'
    assert alerts['or'] == '(direction.eq.inbound,wa_status.is.null,wa_status.not.in.(failed,skipped,unknown))'
