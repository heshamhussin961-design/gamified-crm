"""Creating a colleague must not reset or adopt an existing Auth identity."""
import inspect
import runpy
import sys
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


@pytest.mark.parametrize('message', ['User already registered', 'email exists', 'already_exists'])
def test_duplicate_email_never_changes_auth_or_employee(client, monkeypatch, message):
    import app
    admin=SimpleNamespace(create_user=Mock(side_effect=RuntimeError(message)),
                          list_users=Mock(),update_user_by_id=Mock())
    database=Mock()
    monkeypatch.setattr(app,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(app,'db',database)
    monkeypatch.setattr(app,'_my_role',lambda:'owner')
    with app.app.test_request_context(json={'email':'existing@example.test','password':'x'*12,'full_name':'Test'}):
        response,status=inspect.unwrap(app.create_employee)()
    assert status==409
    assert 'لم يتغير' in response.get_json()['message']
    admin.list_users.assert_not_called()
    admin.update_user_by_id.assert_not_called()
    database.table.assert_not_called()


def test_new_identity_is_inserted_with_phone_not_upserted(client,monkeypatch):
    import app
    admin=SimpleNamespace(create_user=Mock(return_value=SimpleNamespace(user=SimpleNamespace(id='fresh-user'))))
    table=Mock()
    table.insert.return_value.execute.return_value=SimpleNamespace(data=[])
    database=SimpleNamespace(table=Mock(return_value=table))
    monkeypatch.setattr(app,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(app,'db',database)
    monkeypatch.setattr(app,'_my_role',lambda:'owner')
    with app.app.test_request_context(json={'email':'new@example.test','password':'x'*12,'full_name':'Test','phone':'+971500000000'}):
        response,status=inspect.unwrap(app.create_employee)()
    assert status==201
    assert table.insert.call_args.args[0]['phone']=='+971500000000'
    assert table.insert.call_args.args[0]['id']=='fresh-user'
    table.upsert.assert_not_called()


def test_bootstrap_duplicate_identity_exits_without_any_adoption(monkeypatch):
    import core,db_client
    monkeypatch.setattr(db_client,'init_clients',lambda:None)
    admin=SimpleNamespace(create_user=Mock(side_effect=RuntimeError('already registered')),
                          list_users=Mock(),update_user_by_id=Mock())
    database=Mock()
    monkeypatch.setattr(core,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(core,'db',database)
    monkeypatch.setattr(sys,'argv',['bootstrap_owner.py','existing@example.test','--password-stdin','New Company'])
    monkeypatch.setattr(sys,'stdin',io.StringIO('temporary-password-123\n'))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(Path(__file__).parents[1]/'deploy/saas/bootstrap_owner.py'),run_name='__main__')
    assert exc.value.code==1
    admin.list_users.assert_not_called()
    admin.update_user_by_id.assert_not_called()
    database.table.assert_not_called()
