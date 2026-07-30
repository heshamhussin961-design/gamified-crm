"""
تدريب موديل تقييم الليدز — اختيار الهدف.

الباج: التدريب كان بيطلب ليدز `closed_won` أو `closed_lost` **بس**،
والواقع صفر من الاتنين. فكان بيرجع «العدد غير كافي» كل مرة، وأوزان
الموديل فضلت أصفار → `sigmoid(0) = 0.5` لكل ليد → ٦١٠ ليد مقيّمين
بقيمتين مختلفتين بس.

القاعدة الجديدة: لو مفيش صفقات مقفولة من الفئتين، ندرّب على
**التفاعل** (تحرّك من `new`) — وبنسمّي اللي الموديل بيتوقّعه بصراحة
عشان محدش يفهم الرقم غلط.
"""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def _leads(statuses):
    return [{'id': f'L{i}', 'status': st, 'contact_count': i % 5,
             'created_at': '2026-06-01T00:00:00', 'phone': '9715000000',
             'email': None, 'source': 'manual', 'project_id': None}
            for i, st in enumerate(statuses)]


# ══════════════════════════════════════════════════════════════
#  الرجوع للتفاعل لما مفيش صفقات مقفولة
# ══════════════════════════════════════════════════════════════

def test_falls_back_to_engagement_when_no_closed_deals(client, admin_supabase):
    """الحالة الحقيقية عنده: صفر closed_won وصفر closed_lost."""
    admin_supabase.set_table_default(
        'leads', _leads(['contacted'] * 15 + ['rejected'] * 12))
    admin_supabase.set_table_default('whatsapp_messages', [])
    admin_supabase.set_table_default('store_items', [])
    res = client.post('/api/admin/ml/train', json={'epochs': 50}, headers=_auth())
    assert res.status_code == 200
    d = res.get_json()['data']
    assert d['label_mode'] == 'engagement'
    assert 'تفاعل' in d['predicts']


def test_engagement_mode_message_is_explicit(client, admin_supabase):
    """الرسالة لازم تقول إن الموديل مش بيتوقّع القفل."""
    admin_supabase.set_table_default(
        'leads', _leads(['interested'] * 15 + ['no_answer'] * 12))
    admin_supabase.set_table_default('whatsapp_messages', [])
    admin_supabase.set_table_default('store_items', [])
    res = client.post('/api/admin/ml/train', json={'epochs': 50}, headers=_auth())
    assert 'التفاعل' in res.get_json()['message']


# ══════════════════════════════════════════════════════════════
#  رفض البيانات غير الكافية
# ══════════════════════════════════════════════════════════════

def test_rejects_when_one_class_missing(client, admin_supabase):
    """كل الليدز متفاعلة = مفيش سلبي = تدريب بلا معنى."""
    admin_supabase.set_table_default('leads', _leads(['contacted'] * 30))
    admin_supabase.set_table_default('whatsapp_messages', [])
    res = client.post('/api/admin/ml/train', json={}, headers=_auth())
    assert res.status_code == 400
    assert 'غير كافية' in res.get_json()['message']


def test_rejects_when_too_few_samples(client, admin_supabase):
    admin_supabase.set_table_default(
        'leads', _leads(['contacted'] * 3 + ['rejected'] * 3))
    admin_supabase.set_table_default('whatsapp_messages', [])
    res = client.post('/api/admin/ml/train', json={}, headers=_auth())
    assert res.status_code == 400


# ══════════════════════════════════════════════════════════════
#  الصلاحية
# ══════════════════════════════════════════════════════════════

def test_training_is_admin_only(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.post('/api/admin/ml/train', json={}, headers=_auth())
    assert res.status_code == 403
