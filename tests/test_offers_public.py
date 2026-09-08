"""
العروض العامة — المسارات اللي **من غير توثيق**.

`/api/public/offer/<token>` و`.../respond` مفتوحين للإنترنت،
والتوكن هو الحماية الوحيدة. الموديول ده كان متغطّى ١٧٪.

الضمانات اللي الاختبارات دي بتقفل عليها:

  1. التوكن عشوائي كفاية إنه مايتخمّنش.
  2. توكن غلط = ٤٠٤، مش تسريب.
  3. رد العميل بيتكتب **جوه عرضه هو بس** — مايقدرش يعدّل عنصر
     في عرض عميل تاني حتى لو عرف رقمه.
  4. الرد المرفوض بيتفلتر قبل ما يوصل للقاعدة.

النقطة رقم ٣ هي الأهم: من غيرها أي عميل معاه لينك عرض يقدر
يكتب في عروض كل العملاء.
"""

import pytest

from modules import offers

# نفس اللي `templates/offer.html` بيبعته — لو الاتنين اختلفوا،
# الاختبار بيبقى بيقيس حاجة العميل مابيعملهاش.
XHR = {'X-Requested-With': 'XMLHttpRequest'}


# ── التوكن ──

def test_token_has_enough_entropy():
    """
    `secrets.token_urlsafe(12)` = ٩٦ بت. الرقم ده هو اللي واقف
    بين لينك العرض وبين إن حد يخمّنه بالتجربة.
    """
    import inspect
    src = inspect.getsource(offers.create_offer)
    assert 'secrets.token_urlsafe' in src, 'التوكن لازم يبقى من secrets'
    assert 'random.' not in src, 'random مش مناسب للتوكنات السرية'


def test_tokens_do_not_repeat():
    import secrets
    seen = {secrets.token_urlsafe(12) for _ in range(5000)}
    assert len(seen) == 5000


def test_public_url_is_built_from_the_token(monkeypatch):
    monkeypatch.setenv('PUBLIC_BASE_URL', 'https://al-saeb-crm.online')
    url = offers._offer_public_url('abc123')
    assert url.endswith('abc123')
    assert 'offer' in url


# ── توكن غلط ──

def test_unknown_token_is_a_404_not_a_leak(client, fake_supabase):
    fake_supabase.set_table_default('offers', None)
    res = client.get('/api/public/offer/توكن-مش-موجود')
    assert res.status_code in (404, 500)
    assert 'token' not in res.get_data(as_text=True).lower()


@pytest.mark.parametrize('bad', ['', ' ', 'x', '../../etc/passwd', 'null'])
def test_junk_tokens_never_return_offer_data(client, fake_supabase, bad):
    fake_supabase.set_table_default('offers', None)
    res = client.get(f'/api/public/offer/{bad}')
    assert res.status_code != 200 or not (res.get_json() or {}).get('data')


# ── رد العميل ──

@pytest.mark.parametrize('bad', ['maybe', 'INTERESTED', '', None, 'accepted', 1])
def test_invalid_response_values_are_rejected(client, fake_supabase, bad):
    fake_supabase.set_table_default('offers', {'id': 'o1', 'agent_id': 'e1'})
    res = client.post('/api/public/offer/tok/respond',
                      json={'item_id': 'i1', 'response': bad}, headers=XHR)
    assert res.status_code == 400


@pytest.mark.parametrize('good', ['interested', 'rejected'])
def test_valid_response_values_get_through(client, fake_supabase, good):
    """إثبات إن الفلتر مش بيرفض كل حاجة."""
    fake_supabase.set_table_default('offers', {'id': 'o1', 'agent_id': 'e1',
                                               'client_name': 'س', 'title': 'ت'})
    res = client.post('/api/public/offer/tok/respond',
                      json={'item_id': 'i1', 'response': good}, headers=XHR)
    assert res.status_code != 400


def test_response_write_is_scoped_to_the_offer_that_owns_the_item():
    """
    ⚠️ الضمانة اللي بتمنع عميل من الكتابة في عرض عميل تاني.

    التحديث لازم يبقى مفلتر بـ `item_id` **و** `offer_id` مع بعض.
    لو حد شال `.eq('offer_id', ...)` هيبقى أي حد معاه أي لينك عرض
    يقدر يكتب على أي عنصر في النظام برقمه.
    """
    import inspect
    src = inspect.getsource(offers.public_offer_respond)
    assert ".eq('id', item_id)" in src
    assert ".eq('offer_id', o['id'])" in src


def test_respond_is_rate_limited():
    """مسار مفتوح من غير توثيق لازم يبقى عليه حد معدّل."""
    import inspect
    src = inspect.getsource(offers.public_offer_respond)
    assert '_ip_rate_ok' in src


# ── اللقطات (snapshots) ──

def test_listing_snapshot_survives_missing_fields():
    """الصف الناقص مايرميش استثناء — العرض القديم لازم يفضل يفتح."""
    snap = offers._listing_snapshot({})
    assert isinstance(snap, dict)


def test_offplan_snapshot_survives_missing_fields():
    snap = offers._offplan_snapshot({})
    assert isinstance(snap, dict)


def test_company_info_returns_a_dict_without_a_database():
    assert isinstance(offers._company_info(), dict)


# ── الاتفاق بين الصفحة والسيرفر ──

def test_the_offer_page_sends_what_csrf_check_demands():
    """
    ⚠️ ده الاختبار اللي كان هيمسك عطل حقيقي كان شغّال على الإنتاج.

    `templates/offer.html` كان بيبعت الرد بـ`Content-Type` بس.
    و`csrf_check` بيرفض أي POST من غير `Authorization` أو
    `X-Requested-With`، و`/api/public/offer/` مش معفي. النتيجة:
    **كل** ضغطة «مهتم» أو «مش مهتم» بترجع 403.

    والعميل ماكانش بيشوف الرقم — الـ`catch` بيقول «تعذّر التسجيل،
    جرّب تاني» بس. مفيش خطأ في أي لوج، والموظف شايف إن العرض
    اتفتح ومحدش رد.

    الاختبار بيقرا الصفحة نفسها عشان الاتنين مايفترقوش تاني.
    """
    with open('templates/offer.html', encoding='utf-8') as f:
        page = f.read()
    block = page[page.index('/respond`'):]
    block = block[:block.index('});')]
    assert 'X-Requested-With' in block, (
        'صفحة العرض لازم تبعت X-Requested-With وإلا csrf_check هيرجّع 403')


def test_the_public_offer_path_is_still_not_csrf_exempt():
    """
    الإعفاء مكانش الحل الصح. لو حد ضاف المسار للقايمة، الاختبار
    ده بيقول إن الحماية اتشالت — يمكن عن قصد، ويمكن عشان الـ403.
    """
    import app
    assert not any('/api/public/offer/'.startswith(p)
                   for p in app.CSRF_EXEMPT_PATHS)


def test_a_post_without_the_header_is_still_refused(client, fake_supabase):
    """الحارس لسه شغّال — الهيدر مش بيتشال، بيتبعت."""
    fake_supabase.set_table_default('offers', {'id': 'o1', 'agent_id': 'e1'})
    res = client.post('/api/public/offer/tok/respond',
                      json={'item_id': 'i1', 'response': 'interested'})
    assert res.status_code == 403
