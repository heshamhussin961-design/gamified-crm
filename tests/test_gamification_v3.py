"""Tests for Gamification V3 endpoints: skills tree, seasons, item trading."""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


# ── SKILLS ────────────────────────────────────────────────────────────

def test_skills_requires_auth(client):
    assert client.get('/api/skills').status_code == 401


def test_skills_list_flags(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'total_xp': 5000, 'syb_coins': 500})
    fake_supabase.set_table_default('skill_nodes', [
        {'key': 'closer_1', 'name': 'A', 'branch': 'closer', 'tier': 1,
         'coin_cost': 100, 'xp_required': 0, 'requires_key': None, 'is_active': True},
        {'key': 'closer_2', 'name': 'B', 'branch': 'closer', 'tier': 2,
         'coin_cost': 300, 'xp_required': 2000, 'requires_key': 'closer_1', 'is_active': True},
    ])
    fake_supabase.set_table_default('employee_skills', [])
    res = client.get('/api/skills', headers=_auth())
    assert res.status_code == 200
    skills = res.get_json()['data']['skills']
    by_key = {s['key']: s for s in skills}
    assert by_key['closer_1']['can_unlock'] is True       # affordable, no prereq
    assert by_key['closer_2']['can_unlock'] is False       # prereq closer_1 not owned
    assert by_key['closer_2']['prereq_ok'] is False


def test_skill_unlock_requires_key(client, fake_supabase):
    res = client.post('/api/skills/unlock', headers=_auth(), json={})
    assert res.status_code == 400


def test_skill_unlock_success(client, fake_supabase):
    fake_supabase.set_rpc_response('unlock_skill', {'success': True, 'skill_key': 'closer_1'})
    res = client.post('/api/skills/unlock', headers=_auth(), json={'skill_key': 'closer_1'})
    assert res.status_code == 200
    assert res.get_json()['data']['success'] is True


def test_skill_unlock_rpc_error(client, fake_supabase):
    fake_supabase.set_rpc_response('unlock_skill', {'error': 'insufficient_coins'})
    res = client.post('/api/skills/unlock', headers=_auth(), json={'skill_key': 'closer_3'})
    assert res.status_code == 400


# ── SEASONS ───────────────────────────────────────────────────────────

def test_seasons_active_inactive_shape(client, fake_supabase):
    # default rpc response has no 'active' key → treated as inactive
    res = client.get('/api/seasons/active', headers=_auth())
    assert res.status_code == 200
    assert 'season' in res.get_json()['data']


def test_seasons_list(client, fake_supabase):
    fake_supabase.set_table_default('seasons', [{'id': '1', 'name': 'Ramadan'}])
    res = client.get('/api/seasons', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['seasons']


def test_create_season_requires_admin(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/admin/seasons', headers=_auth(),
                      json={'name': 'X', 'slug': 'x', 'ends_at': '2026-07-01'})
    assert res.status_code == 403


def test_create_season_validation(client, admin_supabase):
    res = client.post('/api/admin/seasons', headers=_auth(), json={'name': 'X'})
    assert res.status_code == 400


def test_create_season_success(client, admin_supabase):
    admin_supabase.set_table_default('seasons', [{'id': 's1', 'name': 'Ramadan'}])
    res = client.post('/api/admin/seasons', headers=_auth(),
                      json={'name': 'Ramadan', 'slug': 'ramadan-2026', 'ends_at': '2026-07-01'})
    assert res.status_code == 200


# ── TRADING ───────────────────────────────────────────────────────────

def test_trades_requires_auth(client):
    assert client.get('/api/trades').status_code == 401


def test_trades_list(client, fake_supabase):
    res = client.get('/api/trades', headers=_auth())
    assert res.status_code == 200
    body = res.get_json()['data']
    assert 'incoming' in body and 'outgoing' in body


def test_trade_create_validation(client, fake_supabase):
    res = client.post('/api/trades/create', headers=_auth(), json={'to_employee': 'x'})
    assert res.status_code == 400


def test_trade_create_success(client, fake_supabase):
    fake_supabase.set_rpc_response('create_trade', {'success': True, 'trade_id': 't1'})
    res = client.post('/api/trades/create', headers=_auth(),
                      json={'to_employee': 'e2', 'purchase_id': 'p1', 'request_coins': 50})
    assert res.status_code == 200


def test_trade_accept_rpc_error(client, fake_supabase):
    fake_supabase.set_rpc_response('accept_trade', {'error': 'insufficient_coins'})
    res = client.post('/api/trades/t1/accept', headers=_auth())
    assert res.status_code == 400


def test_trade_accept_success(client, fake_supabase):
    fake_supabase.set_rpc_response('accept_trade', {'success': True, 'status': 'accepted'})
    res = client.post('/api/trades/t1/accept', headers=_auth())
    assert res.status_code == 200


def test_trade_respond_invalid_action(client, fake_supabase):
    res = client.post('/api/trades/t1/respond', headers=_auth(), json={'action': 'bogus'})
    assert res.status_code == 400


def test_trade_respond_decline(client, fake_supabase):
    fake_supabase.set_rpc_response('respond_trade', {'success': True, 'status': 'declined'})
    res = client.post('/api/trades/t1/respond', headers=_auth(), json={'action': 'decline'})
    assert res.status_code == 200
