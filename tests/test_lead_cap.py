"""
اختبارات قانون سقف الليدز المفتوحة.

الخلفية (يوليو ٢٠٢٦): ٩,١٥٥ ليد من ٩,٦٢٩ ملهمش صاحب، و٣٧ تواصل
حقيقي مع عميل في شهرين. التوزيع الجماعي بيحوّل الكومة من "ملهاش
صاحب" لـ"كبيرة أوي" — والاتنين نتيجتهم واحدة: محدش بيفتحها.

السقف بيخلّي الموظف ياخد دفعة يقدر يخلّصها، ومايقدرش ياخد جداد إلا
لما يحرّك اللي معاه.
"""

import json

ME = 'test-user-id'


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _set_open(fake, n):
    """الفيك بيرجّع count من طول القايمة — نخلّي عدد المفتوح = n."""
    fake.set_table_default('leads', [{'id': f'L{i}'} for i in range(n)])


# ══════════════════════════════════════════════════════════════
#  /api/lead-pool/capacity
# ══════════════════════════════════════════════════════════════

def test_capacity_reports_remaining(client, fake_supabase):
    _set_open(fake_supabase, 30)
    res = client.get('/api/lead-pool/capacity', headers=_auth())
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['open'] == 30
    assert d['cap'] == 100
    assert d['remaining'] == 70


def test_capacity_never_negative(client, fake_supabase):
    _set_open(fake_supabase, 150)
    res = client.get('/api/lead-pool/capacity', headers=_auth())
    assert res.get_json()['data']['remaining'] == 0


# ══════════════════════════════════════════════════════════════
#  الاستلام من البول
# ══════════════════════════════════════════════════════════════

# ⚠️ الاستلام بقى مقصور على admin/manager/owner (كوميت
# 4486ae4، ٢٠٢٦-٠٨-٢٨) — المندوب بقى مايقدرش ياخد لنفسه من
# البول، التوزيع قرار المدير. الاختبارات دي بتستخدم admin_supabase
# عشان تعكس الدور المسموح فعليًا، مش تجرّب سلوك اتلغى.

def test_claim_blocked_at_cap(client, admin_supabase):
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    _set_open(admin_supabase, 100)
    res = client.post('/api/lead-pool/claim',
                      data=json.dumps({'lead_ids': ['A']}),
                      content_type='application/json', headers=_auth())
    assert res.status_code == 409
    # محصلش أي تحديث — الرفض قبل ما يوصل للجدول
    assert not [c for c in admin_supabase.calls() if c.get('op') == 'update']


def test_claim_blocked_when_batch_exceeds_remaining(client, admin_supabase):
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    _set_open(admin_supabase, 95)          # فاضل 5
    res = client.post('/api/lead-pool/claim',
                      data=json.dumps({'lead_ids': [f'L{i}' for i in range(10)]}),
                      content_type='application/json', headers=_auth())
    assert res.status_code == 409
    assert '5' in res.get_json()['message']   # الرسالة بتقول الرقم المتاح


def test_claim_allowed_under_cap(client, admin_supabase):
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    _set_open(admin_supabase, 10)
    res = client.post('/api/lead-pool/claim',
                      data=json.dumps({'lead_ids': ['A', 'B']}),
                      content_type='application/json', headers=_auth())
    assert res.status_code == 200
    assert any(c.get('op') == 'update' for c in admin_supabase.calls())


def test_claim_still_rejects_empty_and_oversized(client, admin_supabase):
    """الفحوصات القديمة لسه شغّالة — السقف مااستبدلهاش."""
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    _set_open(admin_supabase, 0)
    r1 = client.post('/api/lead-pool/claim', data=json.dumps({'lead_ids': []}),
                     content_type='application/json', headers=_auth())
    assert r1.status_code == 400
    r2 = client.post('/api/lead-pool/claim',
                     data=json.dumps({'lead_ids': [f'L{i}' for i in range(101)]}),
                     content_type='application/json', headers=_auth())
    assert r2.status_code == 400


# ══════════════════════════════════════════════════════════════
#  التوزيع الجماعي (أدمن)
# ══════════════════════════════════════════════════════════════

def test_bulk_assign_clamped_to_capacity(client, admin_supabase):
    """مندوب واحد معاه 60 مفتوح → الطاقة 40 → limit=1000 يتقصّ لـ40."""
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    admin_supabase.set_table_default('leads', [{'id': f'L{i}'} for i in range(60)])
    admin_supabase.set_rpc_response('distribute_leads_to_agents',
                                    {'success': True, 'leads_assigned': 40})
    res = client.post('/api/leads/bulk-assign', json={'limit': 1000}, headers=_auth())
    assert res.status_code == 200
    rpc = [c for c in admin_supabase.rpc_calls()
           if c['name'] == 'distribute_leads_to_agents']
    assert rpc and rpc[0]['args']['p_limit'] == 40


def test_bulk_assign_blocked_when_everyone_full(client, admin_supabase):
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    admin_supabase.set_table_default('leads', [{'id': f'L{i}'} for i in range(100)])
    res = client.post('/api/leads/bulk-assign', json={'limit': 500}, headers=_auth())
    assert res.status_code == 409
    assert not [c for c in admin_supabase.rpc_calls()
                if c['name'] == 'distribute_leads_to_agents']


def test_bulk_assign_override_bypasses_cap(client, admin_supabase):
    """الأدمن يقدر يتخطّى السقف صراحةً — القانون مش سجن."""
    admin_supabase.set_table_default('employees', [{'id': ME, 'role': 'admin'}])
    admin_supabase.set_table_default('leads', [{'id': f'L{i}'} for i in range(100)])
    admin_supabase.set_rpc_response('distribute_leads_to_agents',
                                    {'success': True, 'leads_assigned': 500})
    res = client.post('/api/leads/bulk-assign',
                      json={'limit': 500, 'override_cap': True}, headers=_auth())
    assert res.status_code == 200
    rpc = [c for c in admin_supabase.rpc_calls()
           if c['name'] == 'distribute_leads_to_agents']
    assert rpc and rpc[0]['args']['p_limit'] == 500
