"""Real breaks use a server-scoped actor and cannot be assigned to employees."""
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("role,expected", [('manager',403),('sales_agent',403),('owner',200),('admin',200)])
def test_office_break_checked_on_server(client,monkeypatch,role,expected):
    import core
    import company_breaks
    monkeypatch.setattr(core,'_role_of',lambda uid:role)
    monkeypatch.setattr(core,'get_tenant',lambda:'a')
    monkeypatch.setattr(core,'_org_for_user',lambda uid:'a')
    monkeypatch.setattr(core,'_is_user_locked',lambda uid:None)
    monkeypatch.setattr(core,'tenant_mode_is_unsafe',lambda:False)
    change=Mock(return_value={'phase':'pending','minutes':10,'canManage':True})
    monkeypatch.setattr(company_breaks,'change',change)
    r=client.post('/api/virtual-office/break',headers={'Authorization':'Bearer fixture-token'},json={'agent':'salma','minutes':10})
    assert r.status_code==expected
    if expected==200:
        change.assert_called_once_with('a','test-user-id','salma',10)
        assert r.json['data']['phase']=='pending'
    else:
        change.assert_not_called()
