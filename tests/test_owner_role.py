"""
دور owner — أعلى من admin مش بديل عنه.

الفخ اللي الاختبارات دي بتقفله: لو `owner` مش بيعدّي من
`@check_role(['admin'])`، الترقية بتبقى تخفيض — بتخسر عشرات
المسارات الإدارية عشان تكسب صلاحية واحدة.
"""

ME = 'test-user-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _as(fake, role):
    fake.set_table_default('employees', {'role': role, 'id': ME})


# ══════════════════════════════════════════════════════════════
#  owner بيرث admin
# ══════════════════════════════════════════════════════════════

def test_owner_passes_admin_only_route(client, fake_supabase):
    _as(fake_supabase, 'owner')
    fake_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': False},
                      headers=_auth())
    assert res.status_code == 200


def test_owner_passes_admin_manager_route(client, fake_supabase):
    _as(fake_supabase, 'owner')
    fake_supabase.set_table_default('wa_accounts', [{'id': 'a', 'label': 'x'}])
    res = client.get('/api/wa/accounts', headers=_auth())
    assert res.status_code == 200


def test_agent_still_blocked(client, fake_supabase):
    _as(fake_supabase, 'sales_agent')
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': False},
                      headers=_auth())
    assert res.status_code == 403


def test_manager_still_blocked_from_admin_only(client, fake_supabase):
    """الترقية مابتفتحش الباب لغير المقصود — المدير لسه ممنوع."""
    _as(fake_supabase, 'manager')
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': False},
                      headers=_auth())
    assert res.status_code == 403


def test_admin_unchanged(client, fake_supabase):
    _as(fake_supabase, 'admin')
    fake_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    res = client.post('/api/wa/accounts/acc-1/bot', json={'enabled': True},
                      headers=_auth())
    assert res.status_code == 200


# ══════════════════════════════════════════════════════════════
#  الاتجاه العكسي مقفول
# ══════════════════════════════════════════════════════════════

def test_admin_does_not_inherit_owner(client, fake_supabase, monkeypatch):
    """
    الأدمن **مش** بياخد صلاحيات الـowner. الوراثة في اتجاه واحد —
    ده كل الغرض من فصل الدور: قراءة محادثات الموظفين مش لكل أدمن.
    """
    import core
    assert 'owner' not in core.ROLE_ALIASES.get('admin', set())
    monkeypatch.setattr(core, 'has_permission', lambda *_a, **_k: False)
    _as(fake_supabase, 'admin')
    res = client.post('/api/wa/chats/c1/export', headers=_auth(),
                      json={'reason': 'تحقيق في تسريب بيانات عملاء'})
    assert res.status_code == 403


def test_aliases_are_one_way():
    import core
    assert core.ROLE_ALIASES['owner'] == {'admin'}
    assert 'manager' not in core.ROLE_ALIASES.get('owner', set())
