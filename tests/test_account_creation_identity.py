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


def test_failed_new_employee_persistence_removes_only_new_auth_identity(client,monkeypatch):
    import app
    admin=SimpleNamespace(create_user=Mock(return_value=SimpleNamespace(user=SimpleNamespace(id='fresh-user'))),delete_user=Mock())
    table=Mock();table.insert.return_value.execute.side_effect=RuntimeError('rental_seat_limit')
    table.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value=SimpleNamespace(data=None)
    monkeypatch.setattr(app,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(app,'db',SimpleNamespace(table=Mock(return_value=table)))
    monkeypatch.setattr(app,'_my_role',lambda:'owner')
    with app.app.test_request_context(json={'email':'new@example.test','password':'x'*12,'full_name':'Test'}):
        response,status=inspect.unwrap(app.create_employee)()
    assert status==409
    admin.delete_user.assert_called_once_with('fresh-user')


def test_lost_write_ack_does_not_remove_successfully_created_employee(client,monkeypatch):
    import app
    admin=SimpleNamespace(create_user=Mock(return_value=SimpleNamespace(user=SimpleNamespace(id='fresh-user'))),delete_user=Mock())
    table=Mock();table.insert.return_value.execute.side_effect=RuntimeError('lost write acknowledgement')
    table.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value=SimpleNamespace(data={'id':'fresh-user','full_name':'Test'})
    monkeypatch.setattr(app,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(app,'db',SimpleNamespace(table=Mock(return_value=table)))
    monkeypatch.setattr(app,'_my_role',lambda:'owner')
    with app.app.test_request_context(json={'email':'new@example.test','password':'x'*12,'full_name':'Test'}):
        response,status=inspect.unwrap(app.create_employee)()
    assert status==201
    admin.delete_user.assert_not_called()


def test_full_subscription_rejects_before_creating_auth(client,monkeypatch):
    import app,rental_billing
    admin=SimpleNamespace(create_user=Mock())
    monkeypatch.setenv('CRM_LICENSE_REQUIRED','1')
    monkeypatch.setattr(rental_billing,'assert_new_seat',Mock(side_effect=rental_billing.RentalError('seat limit',409)))
    monkeypatch.setattr(app,'supabase',SimpleNamespace(auth=SimpleNamespace(admin=admin)))
    monkeypatch.setattr(app,'_my_role',lambda:'owner')
    with app.app.test_request_context(json={'email':'new@example.test','password':'x'*12,'full_name':'Test'}):
        response,status=inspect.unwrap(app.create_employee)()
    assert status==409
    admin.create_user.assert_not_called()
