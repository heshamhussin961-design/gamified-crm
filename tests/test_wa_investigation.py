"""
الوصول التحقيقي: صندوق المندوب، الحجز، التصدير كدليل.

ثلاث قواعد بتتأكد هنا:
  ١. المندوب يشوف محادثات عملائه هو — عشان الربط يبقى مكسب ليه
     مش مجرد مراقبة عليه.
  ٢. الحجز التحقيقي والتصدير محتاجين صلاحية `wa.investigate` /
     `wa.hold.manage` — مش مجرد إنك أدمن.
  ٣. التصدير بيقول الحقيقة عن سلامة السلسلة، حتى لو الحقيقة إنها
     مكسورة. تصدير بيدّعي السلامة أضعف من تصدير بيعترف بالكسر.
"""

import pytest

import modules.messaging as messaging

ME = 'test-user-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


@pytest.fixture
def owner(fake_supabase, monkeypatch):
    """مستخدم عنده صلاحيات التحقيق."""
    monkeypatch.setattr(messaging, 'has_permission', lambda *_a, **_k: True,
                        raising=False)
    import core
    monkeypatch.setattr(core, 'has_permission', lambda *_a, **_k: True)
    return fake_supabase


@pytest.fixture
def not_owner(fake_supabase, monkeypatch):
    import core
    monkeypatch.setattr(core, 'has_permission', lambda *_a, **_k: False)
    return fake_supabase


# ══════════════════════════════════════════════════════════════
#  صندوق وارد المندوب
# ══════════════════════════════════════════════════════════════

def test_agent_sees_only_own_lead_chats(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    monkeypatch.setattr(messaging, '_wa_my_lead_ids', lambda: ['lead-1'])
    fake_supabase.set_table_default('wa_chats', [{'id': 'c1', 'lead_id': 'lead-1'}])
    res = client.get('/api/wa/my/chats', headers=_auth())
    assert res.status_code == 200
    assert res.get_json()['data']['chats']


def test_agent_with_no_leads_sees_empty(client, fake_supabase, monkeypatch):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': ME})
    monkeypatch.setattr(messaging, '_wa_my_lead_ids', lambda: [])
    res = client.get('/api/wa/my/chats', headers=_auth())
    assert res.get_json()['data']['chats'] == []


def test_admin_sees_all_chats(client, admin_supabase):
    admin_supabase.set_table_default('wa_chats', [{'id': 'c1'}, {'id': 'c2'}])
    res = client.get('/api/wa/my/chats', headers=_auth())
    assert len(res.get_json()['data']['chats']) == 2


# ══════════════════════════════════════════════════════════════
#  الحجز التحقيقي
# ══════════════════════════════════════════════════════════════

def test_hold_requires_permission(client, not_owner):
    res = client.post('/api/wa/holds', headers=_auth(),
                      json={'account_id': 'a', 'subject_id': 's',
                            'reason': 'تحقيق في تسريب بيانات عملاء'})
    assert res.status_code == 403


def test_hold_requires_written_reason(client, owner):
    res = client.post('/api/wa/holds', headers=_auth(),
                      json={'account_id': 'a', 'subject_id': 's', 'reason': 'مش عارف'})
    assert res.status_code == 400


def test_hold_requires_ids(client, owner):
    res = client.post('/api/wa/holds', headers=_auth(),
                      json={'reason': 'تحقيق في تسريب بيانات عملاء'})
    assert res.status_code == 400


def test_hold_start_records_reason(client, owner):
    owner.set_table_default('wa_holds', [{'id': 'h1', 'active': True}])
    res = client.post('/api/wa/holds', headers=_auth(),
                      json={'account_id': 'a', 'subject_id': 's',
                            'reason': 'تحقيق في تسريب بيانات عملاء لمنافس'})
    assert res.status_code == 200
    logged = [c for c in owner.calls()
              if c.get('op') == 'insert' and isinstance(c.get('data'), dict)
              and c['data'].get('action') == 'hold_start']
    assert logged, 'لازم يتسجّل في wa_access_log'
    assert 'تسريب' in logged[0]['data']['reason']


# ══════════════════════════════════════════════════════════════
#  التصدير كدليل
# ══════════════════════════════════════════════════════════════

def _chain(msgs):
    """يبني سلسلة هاش صحيحة على قايمة رسايل."""
    prev = None
    for m in msgs:
        m['prev_hash'] = prev
        m['row_hash'] = messaging._wa_row_hash(prev, m['wa_msg_id'], m['direction'],
                                               m['body'], m['ts'])
        prev = m['row_hash']
    return msgs


def test_export_requires_permission(client, not_owner):
    res = client.post('/api/wa/chats/c1/export', headers=_auth(),
                      json={'reason': 'تحقيق في تسريب بيانات'})
    assert res.status_code == 403


def test_export_requires_reason(client, owner):
    res = client.post('/api/wa/chats/c1/export', headers=_auth(), json={'reason': 'ا'})
    assert res.status_code == 400


def test_export_verifies_intact_chain(client, owner):
    msgs = _chain([
        {'wa_msg_id': 'm1', 'direction': 'inbound', 'body': 'عايز شقة', 'ts': '2026-07-01T10:00:00'},
        {'wa_msg_id': 'm2', 'direction': 'outbound', 'body': 'تمام', 'ts': '2026-07-01T10:01:00'},
    ])
    owner.set_table_default('wa_chats', [{'id': 'c1', 'phone': '971500000001'}])
    owner.set_table_default('wa_messages', msgs)
    res = client.post('/api/wa/chats/c1/export', headers=_auth(),
                      json={'reason': 'تحقيق في تسريب بيانات عملاء'})
    assert res.status_code == 200
    integ = res.get_json()['data']['integrity']
    assert integ['verified'] is True
    assert integ['broken_at_message'] is None


def test_export_detects_tampering(client, owner):
    """رسالة اتعدّلت بعد التخزين لازم تبان — مش تتخفي."""
    msgs = _chain([
        {'wa_msg_id': 'm1', 'direction': 'inbound', 'body': 'عايز شقة', 'ts': '2026-07-01T10:00:00'},
        {'wa_msg_id': 'm2', 'direction': 'outbound', 'body': 'تمام', 'ts': '2026-07-01T10:01:00'},
    ])
    msgs[1]['body'] = 'كلام اتحط بعدين'      # عبث بعد بناء السلسلة
    owner.set_table_default('wa_chats', [{'id': 'c1'}])
    owner.set_table_default('wa_messages', msgs)
    res = client.post('/api/wa/chats/c1/export', headers=_auth(),
                      json={'reason': 'تحقيق في تسريب بيانات عملاء'})
    integ = res.get_json()['data']['integrity']
    assert integ['verified'] is False
    assert integ['broken_at_message'] == 2


def test_export_is_logged(client, owner):
    owner.set_table_default('wa_chats', [{'id': 'c1'}])
    owner.set_table_default('wa_messages', [])
    client.post('/api/wa/chats/c1/export', headers=_auth(),
                json={'reason': 'تحقيق في تسريب بيانات عملاء'})
    logged = [c for c in owner.calls()
              if c.get('op') == 'insert' and isinstance(c.get('data'), dict)
              and c['data'].get('action') == 'export']
    assert logged, 'كل تصدير لازم يتسجّل — ده اللي بيحمي المحقّق نفسه'


# ══════════════════════════════════════════════════════════════
#  سلسلة الهاش
# ══════════════════════════════════════════════════════════════

def test_hash_changes_with_body():
    a = messaging._wa_row_hash(None, 'm1', 'inbound', 'أهلاً', 't')
    b = messaging._wa_row_hash(None, 'm1', 'inbound', 'أهلااا', 't')
    assert a != b


def test_hash_depends_on_previous():
    a = messaging._wa_row_hash('AAA', 'm1', 'inbound', 'أهلاً', 't')
    b = messaging._wa_row_hash('BBB', 'm1', 'inbound', 'أهلاً', 't')
    assert a != b
