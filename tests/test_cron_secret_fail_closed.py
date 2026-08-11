"""
حراس الكرون في modules/messaging.py لازم يفشلوا **مقفولين**.

⚠️ الشكل اللي كان موجود:

    secret = os.getenv('CRON_SECRET', '')
    if secret and request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)

`secret` الفاضي قيمة كاذبة، فالشرط كله كان بيتخطى — يعني **السر
الناقص كان بيلغي الحراسة بدل ما يقفل المسار**.

التلات مسارات دي بيبعتوا واتساب جماعي: متابعة كل المحادثات الساكتة،
تذكير كل الموظفين، وتواصل جماعي بـ`daily_cap` جاي من بودي الطلب.
يعني الفتحة كانت: أي حد على النت يفضّي رصيد الواتساب ويجيب حظر من
ميتا على رقم الشركة.

الاختبارات دي بتثبّت الحالتين اللي بتفرّق: السر الناقص، والسر الغلط.
"""

import pytest

CRON_ROUTES = [
    '/api/bot/followups/run',
    '/api/escalations/run',
    '/api/bot/outreach/run',
]


@pytest.mark.parametrize('route', CRON_ROUTES)
def test_closed_when_secret_not_configured(client, fake_supabase,
                                           monkeypatch, route):
    """مفيش CRON_SECRET = المسار مقفول. دي الحالة اللي كانت مفتوحة."""
    monkeypatch.delenv('CRON_SECRET', raising=False)
    res = client.post(route, json={})
    assert res.status_code == 403, (
        f'{route} رد بـ{res.status_code} من غير سر متظبط — '
        'المفروض 403. الحارس رجع يفشل مفتوح.'
    )


@pytest.mark.parametrize('route', CRON_ROUTES)
def test_closed_on_wrong_secret(client, fake_supabase, monkeypatch, route):
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    res = client.post(route, json={},
                      headers={'X-Cron-Secret': 'wrong'})
    assert res.status_code == 403


@pytest.mark.parametrize('route', CRON_ROUTES)
def test_closed_on_empty_header(client, fake_supabase, monkeypatch, route):
    """هيدر فاضي مايعديش حتى لو السر متظبط."""
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    res = client.post(route, json={}, headers={'X-Cron-Secret': ''})
    assert res.status_code == 403


@pytest.mark.parametrize('route', CRON_ROUTES)
def test_secret_opens_the_route(client, fake_supabase, monkeypatch, route):
    """
    بالسر الصح الحارس بيعدّي.

    مابنأكدش على 200: كل مسار بيروح لمنطق مختلف (بوت/تصعيد/تواصل)
    وممكن يرد 400 لو ناقصه بارامتر زي `template`. المهم إنه **مش
    403** — يعني الحارس عدّى والباقي شغل المسار نفسه.
    """
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    res = client.post(route, json={},
                      headers={'X-Cron-Secret': 's3cret'})
    assert res.status_code != 403
