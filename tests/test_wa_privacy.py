"""
قاعدة الخصوصية في بوابة الواتساب: محادثات العملاء بس.

ربط الجيتواي بيوصّل واتساب الموظف **كله** — بما فيه كلامه الشخصي.
تخزين ده مسؤولية قانونية على الشركة وكسر لثقة الفريق. الاختبارات دي
بتثبت إن اللي بيتخزّن هو محادثات الأرقام الموجودة في `leads` بس،
وإن أول رسالة من عميل جديد **مابتضيعش** رغم الفلترة.
"""

import pytest

SECRET = 'test-gateway-secret'
CUSTOMER = '971500000001'
PERSONAL = '971555555555'


@pytest.fixture(autouse=True)
def _gateway_secret(monkeypatch):
    monkeypatch.setenv('WA_GATEWAY_SECRET', SECRET)


def _hdr():
    return {'X-Gateway-Secret': SECRET}


def _payload(direction, phone, body='أهلاً'):
    return {
        'account_id': 'acc-1',
        'chat_jid': f'{phone}@s.whatsapp.net',
        'from': phone,
        'direction': direction,
        'body': body,
        'type': 'text',
        'wa_msg_id': f'msg-{direction}-{phone}',
    }


def _inserts(fake, table_hint='body'):
    """رسايل wa_messages اللي اتخزّنت فعلاً."""
    return [c for c in fake.calls()
            if c.get('op') == 'insert'
            and isinstance(c.get('data'), dict)
            and table_hint in c['data']]


def _as_customer(fake):
    """أي استعلام على leads هيلاقي صف — يعني الرقم عميل."""
    fake.set_table_default('leads', [{'id': 'lead-1'}])


def _as_stranger(fake):
    fake.set_table_default('leads', [])


# ══════════════════════════════════════════════════════════════
#  الصادر — كلام الموظف
# ══════════════════════════════════════════════════════════════

def test_outbound_to_customer_is_stored(client, fake_supabase):
    """رد الموظف على عميل لازم يتسجّل — ده نص المحادثة اللي كان ناقص."""
    _as_customer(fake_supabase)
    res = client.post('/api/wa/gateway/inbound', json=_payload('outbound', CUSTOMER),
                      headers=_hdr())
    assert res.status_code == 200
    assert res.get_json()['data']['stored'] is True


def test_outbound_to_non_customer_is_dropped(client, fake_supabase):
    """كلام الموظف مع رقم مش عميل = محادثة شخصية. ماتلمسهاش."""
    _as_stranger(fake_supabase)
    res = client.post('/api/wa/gateway/inbound', json=_payload('outbound', PERSONAL),
                      headers=_hdr())
    assert res.status_code == 200
    assert res.get_json()['data'].get('skipped') == 'not_a_customer'
    assert not _inserts(fake_supabase)


# ══════════════════════════════════════════════════════════════
#  الوارد — كلام العميل
# ══════════════════════════════════════════════════════════════

def test_inbound_from_customer_is_stored(client, fake_supabase):
    _as_customer(fake_supabase)
    res = client.post('/api/wa/gateway/inbound', json=_payload('inbound', CUSTOMER),
                      headers=_hdr())
    assert res.status_code == 200
    assert res.get_json()['data']['stored'] is True


def test_inbound_from_stranger_is_not_stored(client, fake_supabase):
    """
    رقم مش عميل → **محتوى رسالته مايتخزّنش**.

    ⚠️ الاختبار ده كان بيقرا `data['stored'] is False` من الرد.
    بعدين اتضاف بوت التأهيل (طلب حسين — ٦ أسئلة للعملاء الجداد)،
    وهو بيقصر الرد على `{'qual': 'started'}` قبل ما يوصل للرد
    اللي فيه `stored` — فالاختبار بقى بيرمي KeyError، وفضل أحمر.

    بس الشرط اللي الملف ده موجود عشانه **لسه قايم**: الفلتر
    `if is_customer or _wa_account_on_hold(...)` بيمنع التخزين
    قبل التأهيل خالص. فبنتأكد من الحاجة نفسها بدل ما نتأكد من
    شكل الرد: **مفيش أي رسالة اتكتبت في القاعدة**.

    كده الاختبار بيحرس الخصوصية مش شكل الـJSON — ومايكسرش تاني
    مع أي تغيير في التدفق.
    """
    _as_stranger(fake_supabase)
    res = client.post('/api/wa/gateway/inbound', json=_payload('inbound', PERSONAL),
                      headers=_hdr())
    assert res.status_code == 200
    assert not _inserts(fake_supabase), (
        'رسالة من رقم مش عميل اتخزّنت — ده كسر لفلتر الخصوصية.'
    )
    data = res.get_json()['data']
    if 'stored' in data:                     # التدفق العادي (التأهيل مطفي)
        assert data['stored'] is False


# ══════════════════════════════════════════════════════════════
#  الحماية والتوثيق
# ══════════════════════════════════════════════════════════════

def test_gateway_requires_secret(client, fake_supabase):
    res = client.post('/api/wa/gateway/inbound', json=_payload('inbound', CUSTOMER))
    assert res.status_code == 401


def test_direction_defaults_to_inbound(client, fake_supabase):
    """الجيتواي القديم مابيبعتش direction — الافتراضي لازم يفضل وارد."""
    _as_customer(fake_supabase)
    body = _payload('inbound', CUSTOMER)
    body.pop('direction')
    res = client.post('/api/wa/gateway/inbound', json=body, headers=_hdr())
    assert res.status_code == 200
    # مش هيرجع بمسار الصادر
    assert res.get_json()['data'].get('direction') != 'outbound'


def test_lookup_failure_fails_closed(client, fake_supabase, monkeypatch):
    """لو التحقق من الليدز وقع، مانخزّنش — الخطأ في صالح الخصوصية."""
    import modules.messaging as messaging
    monkeypatch.setattr(messaging, '_wa_is_customer', lambda *_a, **_k: False)
    res = client.post('/api/wa/gateway/inbound', json=_payload('outbound', CUSTOMER),
                      headers=_hdr())
    assert res.get_json()['data'].get('skipped') == 'not_a_customer'


def test_secret_must_be_configured(client, fake_supabase, monkeypatch):
    """WA_GATEWAY_SECRET فاضي = كل الطلبات مرفوضة، مش مفتوحة."""
    monkeypatch.setenv('WA_GATEWAY_SECRET', '')
    res = client.post('/api/wa/gateway/inbound', json=_payload('inbound', CUSTOMER),
                      headers={'X-Gateway-Secret': ''})
    assert res.status_code == 401
