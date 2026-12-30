"""Local-only fixtures for the pending authenticated workspace profile."""
from types import SimpleNamespace
from uuid import UUID

import pytest

import core
import db_client

A, B = (str(UUID(int=n)) for n in (1, 2))


def test_membership_is_checked_in_the_selected_org(fake_supabase, monkeypatch):
    from verified_org import bind_member
    bound = []
    monkeypatch.setattr(db_client.db, 'set_org', bound.append, raising=False)
    for org in (A, B, A):
        fake_supabase.set_table_default('employees', [{'id': 'staff', 'organization_id': org, 'is_active': True, 'is_locked': False}])
        user = SimpleNamespace(app_metadata={'organization_id': org})
        assert bind_member('staff', user) == org
        assert bound[-1] == core.get_tenant() == org
        core.clear_tenant()
        assert core.get_tenant() is None


@pytest.mark.parametrize('metadata', [{}, {'organization_id': 'invalid'}, {'organization_id': B}])
def test_missing_or_unconfirmed_membership_has_no_context(fake_supabase, monkeypatch, metadata):
    from verified_org import bind_member
    monkeypatch.setattr(db_client.db, 'set_org', lambda org: None, raising=False)
    fake_supabase.set_table_default('employees', [{'id': 'staff', 'organization_id': A}])
    user = SimpleNamespace(app_metadata=metadata)
    assert bind_member('staff', user) is None
    assert core.get_tenant() is None

@pytest.mark.parametrize('level,required', [('aal2', False), ('aal1', True), ('', True)])
def test_held_mfa_requires_second_factor_for_protected_requests(monkeypatch, level, required):
    monkeypatch.setattr(core, 'BARQ_REQUIRE_MFA', True)
    monkeypatch.setattr(core, '_jwt_aal', lambda token: level)
    assert core.mfa_incomplete('fixture', SimpleNamespace(factors=[])) is required


def test_held_profile_binds_in_require_auth(client, fake_supabase, monkeypatch):
    from flask import Flask
    monkeypatch.setattr(core, 'BARQ_STRICT_ORG', True)
    monkeypatch.setattr(core, 'MULTI_TENANT', True)
    monkeypatch.setattr(core, 'mfa_incomplete', lambda *args: False)
    monkeypatch.setattr(db_client.db, 'set_org', lambda org: None, raising=False)
    user = SimpleNamespace(app_metadata={}, email='preview@example.test')
    monkeypatch.setattr(core, '_verify_token_cached', lambda token: ('staff', user))
    fixture = Flask(__name__)
    with fixture.test_request_context('/fixture', headers={'Authorization': 'Bearer fixture'}):
        response = fixture.make_response(core.require_auth(lambda: 'ok')())
        assert response.status_code == 403
        assert core.get_tenant() is None

@pytest.mark.parametrize('active,locked', [(False,False), (True,True), (None,None)])
def test_membership_requires_an_active_record(fake_supabase, monkeypatch, active, locked):
    from verified_org import bind_member
    monkeypatch.setattr(db_client.db, 'set_org', lambda org: None, raising=False)
    fake_supabase.set_table_default('employees', [{
        'id': 'staff', 'organization_id': A, 'is_active': active, 'is_locked': locked,
    }])
    user = SimpleNamespace(app_metadata={'organization_id': A})
    assert bind_member('staff', user) is None
    assert core.get_tenant() is None


def test_bound_request_returns_only_its_workspace(client, fake_supabase, monkeypatch):
    from flask import Flask
    fixture = Flask(__name__)
    monkeypatch.setattr(core, 'BARQ_STRICT_ORG', True)
    monkeypatch.setattr(core, 'BARQ_REQUIRE_MFA', True)
    monkeypatch.setattr(core, 'MULTI_TENANT', True)
    monkeypatch.setattr(core, '_jwt_aal', lambda token: 'aal2')
    monkeypatch.setattr(db_client.db, 'set_org', lambda org: None, raising=False)
    user = SimpleNamespace(app_metadata={'organization_id': A}, email='preview@example.test')
    monkeypatch.setattr(core, '_verify_token_cached', lambda token: ('staff', user))
    fake_supabase.set_table_default('employees', [{
        'id':'staff','organization_id':A,'is_active':True,'is_locked':False,
    }])
    try:
        with fixture.test_request_context('/fixture', headers={'Authorization': 'Bearer fixture'}):
            response = fixture.make_response(core.require_auth(lambda: core.get_tenant())())
            assert response.status_code == 200
            assert response.get_data(as_text=True) == A
    finally:
        core.clear_tenant()


def test_held_profile_requires_an_explicit_workspace(monkeypatch):
    monkeypatch.setattr(core, 'BARQ_STRICT_ORG', True)
    monkeypatch.setattr(core, 'DEFAULT_ORG_ID', A)
    monkeypatch.setattr(core, '_default_ok', True)
    assert core.tenant_default() is None
