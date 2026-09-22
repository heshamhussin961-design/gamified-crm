"""
الفرق الخاصة — طلب حسين (٢٢ سبتمبر ٢٠٢٦).

ليدز أعضاء الفريق الخاص مايشوفهاش ولا يوزّع عليها غير المالك —
حتى الأدمن والمانيجر. الاختبارات دي بتحرس الأربع حاجات اللي لو
وقعت الإخفاء كله يبقى شكلي:

  ١. الأدمن اللي بيفتح ليد عضو بالرابط المباشر ياخد 404.
  ٢. الأدمن مايقدرش يحوّل ليد لعضو.
  ٣. الأدمن مايقدرش يضيف نفسه (أو حد) للفريق الخاص.
  ٤. لو الفحص نفسه وقع، الرد رفض (503) مش سماح.
"""
import pytest

import core

AUTH = {'Authorization': 'Bearer fake-token'}
LEAD = '11111111-1111-1111-1111-111111111111'
MEMBER = 'member-1'


@pytest.fixture
def private(monkeypatch):
    """عضو واحد في فريق خاص، والمستخدم الحالي أدمن مش المالك."""
    monkeypatch.setattr(core, 'private_team_member_ids', lambda: {MEMBER})
    monkeypatch.setattr(core, 'is_accounts_owner', lambda uid: False)


def test_owner_sees_everything(monkeypatch):
    monkeypatch.setattr(core, 'private_team_member_ids', lambda: {MEMBER})
    monkeypatch.setattr(core, 'is_accounts_owner', lambda uid: True)
    assert core.hidden_lead_owner_ids('owner-id') == set()
    assert core.deny_private_assign('owner-id', MEMBER) is None


def test_member_not_hidden_from_himself(private):
    assert core.hidden_lead_owner_ids(MEMBER) == set()
    assert core.hidden_lead_owner_ids('admin-id') == {MEMBER}


def test_admin_cannot_assign_to_member(private, client):
    with client.application.test_request_context():
        resp = core.deny_private_assign('admin-id', MEMBER)
        assert resp is not None and resp[1] == 403
        assert core.deny_private_assign('admin-id', 'someone-else') is None


def test_check_failure_denies(monkeypatch, client):
    def boom():
        raise RuntimeError('db down')
    monkeypatch.setattr(core, 'private_team_member_ids', boom)
    with client.application.test_request_context():
        resp = core.deny_private_assign('admin-id', MEMBER)
        assert resp[1] == 503


def test_direct_lead_link_is_404(private, client, admin_supabase):
    admin_supabase.set_table_default('leads', [{'id': LEAD, 'assigned_to': MEMBER}])
    r = client.get(f'/api/leads/{LEAD}/notes', headers=AUTH)
    assert r.status_code == 404


def test_other_leads_still_open(private, client, admin_supabase):
    admin_supabase.set_table_default('leads', [{'id': LEAD, 'assigned_to': 'someone-else'}])
    r = client.get(f'/api/leads/{LEAD}/notes', headers=AUTH)
    assert r.status_code != 404


def test_admin_cannot_join_private_team(private, client, admin_supabase, monkeypatch):
    import app as app_mod
    admin_supabase.set_table_default('teams', [{'id': 'team-1'}])
    with client.application.test_request_context():
        from flask import request
        request.user_id = 'admin-id'
        # app.py مستورد `is_accounts_owner` باسمه — لازم يتبدّل هناك كمان
        monkeypatch.setattr(app_mod, 'is_accounts_owner', lambda uid: False)
        resp = app_mod._team_change_denied('admin-id', 'team-1')
        assert resp is not None and resp[1] == 403
