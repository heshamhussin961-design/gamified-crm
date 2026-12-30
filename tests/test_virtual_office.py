"""Synthetic employees and workflow signals. No identity provider or worker needed."""
from datetime import datetime, timedelta, timezone

import pytest

AUTH = {'Authorization': 'Bearer fixture-token'}
NOW = datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc)


def employee(ref='test-user-id', **values):
    return dict(dict(id=ref, organization_id='a', full_name='Fixture', role='manager',
                     is_active=True, is_locked=False, last_seen_at=NOW.isoformat(),
                     status='working', total_calls=4, total_deals=1, total_leads=8), **values)


@pytest.fixture
def office(client, monkeypatch, fake_supabase):
    import core
    from modules import virtual_office as vo
    monkeypatch.setattr(core, '_role_of', lambda uid: 'manager')
    monkeypatch.setattr(core, '_org_for_user', lambda uid: 'a')
    monkeypatch.setattr(core, 'get_tenant', lambda: 'a')
    monkeypatch.setattr(core, '_is_user_locked', lambda uid: None)
    monkeypatch.setattr(core, 'tenant_mode_is_unsafe', lambda: False)
    monkeypatch.setattr(core, 'db', fake_supabase)
    monkeypatch.setattr(vo, '_steps', lambda org, actor: [])
    fake_supabase.set_table_default('employees', [employee(last_seen_at=datetime.now(timezone.utc).isoformat())])
    fake_supabase.set_table_default('actions_log', [])
    fake_supabase.set_table_default('teams', [])
    return vo


def test_route_requires_eligible_role(client, office, monkeypatch):
    import core
    assert client.get('/api/virtual-office').status_code == 401
    monkeypatch.setattr(core, '_role_of', lambda uid: 'sales_agent')
    assert client.get('/api/virtual-office', headers=AUTH).status_code == 403


def test_scoped_members_and_roster(client, office, fake_supabase):
    from company_workflows import AGENTS
    res = client.get('/api/virtual-office?organization_id=b', headers=AUTH)
    assert res.status_code == 200
    assert 'no-store' in res.headers['Cache-Control']
    members = res.get_json()['data']['members']
    assert [m['ref'] for m in members if m['kind'] == 'human'] == ['test-user-id']
    agents = [m for m in members if m['kind'] == 'agent']
    assert {a['ref'] for a in agents} == set(AGENTS) and len(agents) == 11
    assert all(a['state'] == 'unknown' and 'task' not in a for a in agents)
    scoped = [c['filters']['organization_id'] for c in fake_supabase.calls()
              if 'organization_id' in c['filters']]
    assert len(scoped) >= 2 and set(scoped) == {'a'}


@pytest.mark.parametrize('patch', [
    {'organization_id': 'b'}, {'is_locked': True}, {'is_active': False}, {'role': 'sales_agent'},
])
def test_membership_rechecked(client, office, fake_supabase, patch):
    fake_supabase.set_table_default('employees', [employee(**patch)])
    assert client.get('/api/virtual-office', headers=AUTH).status_code == 403


@pytest.mark.parametrize('state,expected', [
    ('in_meeting', 'meeting'), ('on_break', 'break'), ('working', 'working'),
    ('in_call', 'call'), ('idle', 'available'),
])
def test_presence_expires(office, state, expected):
    row = employee(status=state, phone='not-for-the-map', email='private@example.invalid')
    card = office._human(row, None, NOW)
    assert card['state'] == expected and card['metrics'] == {'deals': 1, 'leads': 8, 'calls': 4}
    assert 'phone' not in card and 'email' not in card
    older = office._human(row, None, NOW + timedelta(minutes=5))
    assert older['state'] == 'offline' and 'task' not in older
    assert office._human(employee(last_seen_at='invalid'), None, NOW)['state'] == 'unknown'


def test_task_selection_and_public_fields(office):
    rows = [dict(agent='yusuf', workflow_id='past', status='succeeded', workflow_status='succeeded',
                 title='Previous', updated_at=NOW, done=1, total=1, leased=False),
            dict(agent='yusuf', workflow_id='now', status='running', workflow_status='running',
                 title='Current', updated_at=NOW, done=1, total=4, leased=True,
                 output='private', instruction='private')]
    card = next(x for x in office._agents(rows) if x['ref'] == 'yusuf')
    assert card['workflowId'] == 'now' and card['progress'] == 25
    assert card['state'] == 'working' and card['task'] == 'Current'
    assert card['metrics'] == {'done': 1, 'pending': 1}
    assert 'private' not in str(card)
    rows[1]['leased'] = False
    assert next(x for x in office._agents(rows) if x['ref'] == 'yusuf')['state'] != 'working'


def test_workflow_failure_is_explicit(client, office, monkeypatch):
    def unavailable(*args):
        raise RuntimeError('fixture')
    monkeypatch.setattr(office, '_steps', unavailable)
    res = client.get('/api/virtual-office', headers=AUTH)
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['partial'] is True
    assert all('metrics' not in m for m in data['members'] if m['kind'] == 'agent')


def test_user_scoped_activity_is_minimal(client, office, fake_supabase):
    import app
    assert app._ACT_DENY.search('/api/virtual-office')
    now = datetime.now(timezone.utc).isoformat()
    fake_supabase.set_table_default('actions_log', [
        dict(employee_id='test-user-id', organization_id='b', action='call_made', created_at=now),
        dict(employee_id='test-user-id', organization_id='a', action='deal_closed',
             created_at=now, details='private notes'),
    ])
    res = client.get('/api/virtual-office', headers=AUTH)
    assert res.status_code == 200
    member = res.get_json()['data']['members'][0]
    assert member['task'] == 'إتمام صفقة'
    assert 'private notes' not in str(member)


def test_planner_has_no_invented_percentage(office):
    rows = [dict(agent='barq', workflow_id='planning', status='planning', workflow_status='planning',
                 title='Planning', updated_at=NOW, done=0, total=0, leased=True)]
    card = next(c for c in office._agents(rows) if c['ref'] == 'barq')
    assert card['state'] == 'working' and card['workflowId'] == 'planning'
    assert 'progress' not in card
    assert card['metrics'] == {'done': 0, 'pending': 0}


def test_office_counts_only_steps_and_shows_waiting_agent(office):
    base = dict(agent='barq', workflow_id='w', status='queued', workflow_status='queued',
                title='Awaiting worker', updated_at=NOW, done=0, total=1, leased=False)
    rows = [base, dict(base, workflow_id='finished', total=0,
                       status='succeeded', workflow_status='succeeded')]
    card = next(c for c in office._agents(rows) if c['ref'] == 'barq')
    assert card['metrics'] == {'done': 0, 'pending': 1}
    assert card['state'] == 'pending' and card['workflowId'] == 'w'
    assert card['progress'] == 0


def test_manager_private_team_not_visible(client, office, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('teams', [dict(id='private-team', organization_id='a')])
    from core import db
    original = db.table

    def table(name):
        query = original(name)
        if name == 'employees':
            def select(fields):
                staff = [employee()]
                if 'full_name' in fields:
                    staff.append(employee('hidden', team_id='private-team'))
                fake_supabase.set_table_default(name, staff)
                return query
            query.select = select
        return query

    monkeypatch.setattr(db, 'table', table)
    data = client.get('/api/virtual-office', headers=AUTH).get_json()['data']
    assert [row['ref'] for row in data['members'] if row['kind'] == 'human'] == ['test-user-id']
