from datetime import datetime,timedelta,timezone
import pytest
import rental_access as access
from rental_billing import RentalError


NOW=datetime(2026,11,8,tzinfo=timezone.utc)


def row(**changes):
    return {'mode':'rental','suspended':False,'reason':'','version':1,'evaluation_until':None,**changes}


def test_rental_expiry_and_renewal_follow_verified_subscription_end():
    assert access.evaluate(row(),NOW+timedelta(seconds=1),NOW)['active']
    assert access.evaluate(row(),NOW,NOW)['read_only']
    assert access.evaluate(row(),NOW-timedelta(days=1),NOW)['read_only']
    assert access.evaluate(row(),NOW+timedelta(days=30),NOW)['active']
    assert access.evaluate(row(),None,NOW)['read_only']


def test_owned_license_and_suspension_and_unconfigured_state():
    assert access.evaluate(row(mode='owned'),now=NOW)['active']
    assert access.evaluate(row(mode='owned',suspended=True),now=NOW)['read_only']
    assert access.evaluate(None,now=NOW)['read_only']
    assert access.evaluate(row(mode='evaluation',evaluation_until=NOW),now=NOW)['read_only']


def test_expiry_preserves_read_export_and_renewal_but_denies_mutations(monkeypatch):
    monkeypatch.setenv('CRM_LICENSE_REQUIRED','1')
    monkeypatch.setattr(access,'status',lambda org:{'active':False,'reason':'expired'})
    for method in ('GET','HEAD','OPTIONS'):
        assert access.write_block('org','/api/leads',method) is None
    assert access.write_block('org','/api/billing/tap/checkout','POST') is None
    for method in ('POST','PATCH','PUT','DELETE'):
        assert access.write_block('org','/api/leads',method)['status']==402
    monkeypatch.setattr(access,'status',lambda org:{'active':True})
    assert access.write_block('org','/api/leads','POST') is None


def test_license_database_failure_denies_new_writes(monkeypatch):
    monkeypatch.setenv('CRM_LICENSE_REQUIRED','1')
    def broken(org):raise OSError('unavailable')
    monkeypatch.setattr(access,'status',broken)
    assert access.write_block('org','/api/leads','POST')['status']==503
    monkeypatch.delenv('CRM_LICENSE_REQUIRED')
    assert access.write_block('org','/api/leads','POST') is None


def test_company_owner_cannot_grant_themselves_license(monkeypatch):
    monkeypatch.delenv('CRM_RENTAL_OPERATOR_IDS',raising=False)
    with pytest.raises(RentalError,match='مسؤول'):
        access.save('company','owner',{'mode':'owned','suspended':False})


def test_evaluation_requires_explicit_timezone_and_valid_mode():
    with pytest.raises(RentalError):access.values({'mode':'evaluation','suspended':False,'evaluation_until':'2026-11-10T15:00'})
    assert access.values({'mode':'evaluation','suspended':False,'evaluation_until':'2026-11-10T15:00+04:00'})['evaluation_until'].tzinfo
    with pytest.raises(RentalError):access.values({'mode':'forever','suspended':False})
    with pytest.raises(RentalError):access.values({'mode':'owned','suspended':'false'})


def test_paid_reservation_is_blocked_after_expiry_before_accounting(monkeypatch):
    import openai_company_agents as provider
    import core
    monkeypatch.setenv('CRM_LICENSE_REQUIRED','1')
    monkeypatch.setattr(access,'status',lambda org:{'active':False})
    monkeypatch.setattr(core,'update_setting',lambda *a,**k:pytest.fail('Reserved money despite expired license'))
    with pytest.raises(RuntimeError,match='اشتراك'):provider._reserve(1)
