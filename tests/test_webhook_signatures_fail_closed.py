"""
توقيعات الويبهوكس الخارجية لازم تفشل **مقفولة**.

⚠️ الشكل اللي كان في التلاتة:

    if APP_SECRET:                 # ← كاذب لو السر ناقص
        if not verify(...):
            return 401             # ← البلوك كله بيتخطى

السر الناقص كان بيلغي التحقق بدل ما يقفل المسار. والمسارات دي
**مفتوحة على النت** وبتكتب في القاعدة:

  /api/webhooks/whatsapp  → بينشئ ليدز ويكتب في سجل المحادثات
  /webhook/facebook       → بينشئ ليدز من حملات الإعلانات
  /api/billing/webhooks/stripe → بيكتب في `subscriptions`

التالت كان الأخطر: طلب غير موقّع بـ
`customer.subscription.created` كان بيدّي أي شركة خطة مدفوعة
ومفعّلة، من غير أي تعامل مع سترايب.

الأسرار متقروءة وقت الاستيراد (ثوابت على مستوى الموديول)، عشان كده
الاختبارات بتستخدم `monkeypatch.setattr` على الموديول نفسه مش
`setenv` — الـsetenv مايأثرش على ثابت اتقرا خلاص.
"""

import hashlib
import hmac
import json

import pytest


def _signed(secret, body_bytes):
    return 'sha256=' + hmac.new(
        secret.encode(), body_bytes, hashlib.sha256).hexdigest()


# ─── واتساب ──────────────────────────────────────────────────────

def test_whatsapp_rejects_when_secret_missing(client, fake_supabase,
                                              monkeypatch):
    """الحالة اللي كانت مفتوحة: مفيش سر = المسار كان بيقبل أي حاجة."""
    from modules import messaging
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', '')
    res = client.post('/api/webhooks/whatsapp',
                      json={'from': '971500000000', 'text': 'مزيّف'})
    assert res.status_code == 401, (
        f'الويبهوك رد بـ{res.status_code} من غير سر — '
        'يعني حقن الليدز لسه مفتوح.'
    )


def test_whatsapp_rejects_wrong_signature(client, fake_supabase, monkeypatch):
    from modules import messaging
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', 's3cret')
    res = client.post('/api/webhooks/whatsapp',
                      json={'from': '971500000000', 'text': 'مزيّف'},
                      headers={'X-Hub-Signature-256': 'sha256=deadbeef'})
    assert res.status_code == 401


def test_whatsapp_rejects_missing_signature_header(client, fake_supabase,
                                                   monkeypatch):
    from modules import messaging
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', 's3cret')
    res = client.post('/api/webhooks/whatsapp',
                      json={'from': '971500000000', 'text': 'x'})
    assert res.status_code == 401


def test_whatsapp_rejects_non_ascii_signature_cleanly(client, fake_supabase,
                                                      monkeypatch):
    """نفس مشكلة `compare_digest` مع النص غير ASCII — لازم 401 مش 500."""
    from modules import messaging
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', 's3cret')
    res = client.post('/api/webhooks/whatsapp',
                      json={'from': '971500000000', 'text': 'x'},
                      headers={'X-Hub-Signature-256': 'sha256=caf\xe9'})
    assert res.status_code == 401, (
        f'رد بـ{res.status_code} بدل 401 — الهيدر المشوّه بيطلّع استثناء.'
    )


def test_whatsapp_accepts_valid_signature(client, fake_supabase, monkeypatch):
    """التوقيع الصح لازم يعدّي — مش بنقفل المسار على ميتا."""
    from modules import messaging
    secret = 's3cret'
    monkeypatch.setattr(messaging, 'WHATSAPP_APP_SECRET', secret)
    body = json.dumps({'from': '971500000000', 'text': 'أهلاً'})
    res = client.post(
        '/api/webhooks/whatsapp',
        data=body,
        content_type='application/json',
        headers={'X-Hub-Signature-256': _signed(secret, body.encode())},
    )
    assert res.status_code != 401, 'التوقيع الصح اترفض'


# ─── فيسبوك ──────────────────────────────────────────────────────

def test_facebook_rejects_when_secret_missing(client, fake_supabase,
                                              monkeypatch):
    # ⚠️ الويبهوك اتنقل لـ`modules/ads.py` وبيقرا FB_APP_SECRET من هناك.
    # الباتش على `app` كان هيعدّي من غير ما يغيّر أي حاجة.
    import modules.ads as app_mod
    monkeypatch.setattr(app_mod, 'FB_APP_SECRET', '')
    res = client.post('/webhook/facebook', json={'entry': []})
    assert res.status_code == 403


def test_facebook_rejects_wrong_signature(client, fake_supabase, monkeypatch):
    # ⚠️ الويبهوك اتنقل لـ`modules/ads.py` وبيقرا FB_APP_SECRET من هناك.
    # الباتش على `app` كان هيعدّي من غير ما يغيّر أي حاجة.
    import modules.ads as app_mod
    monkeypatch.setattr(app_mod, 'FB_APP_SECRET', 's3cret')
    res = client.post('/webhook/facebook', json={'entry': []},
                      headers={'X-Hub-Signature-256': 'sha256=deadbeef'})
    assert res.status_code == 403


def test_facebook_accepts_valid_signature(client, fake_supabase, monkeypatch):
    # ⚠️ الويبهوك اتنقل لـ`modules/ads.py` وبيقرا FB_APP_SECRET من هناك.
    # الباتش على `app` كان هيعدّي من غير ما يغيّر أي حاجة.
    import modules.ads as app_mod
    secret = 's3cret'
    monkeypatch.setattr(app_mod, 'FB_APP_SECRET', secret)
    body = json.dumps({'entry': []})
    res = client.post(
        '/webhook/facebook',
        data=body,
        content_type='application/json',
        headers={'X-Hub-Signature-256': _signed(secret, body.encode())},
    )
    assert res.status_code != 403


def test_facebook_rejects_non_ascii_signature_cleanly(client, fake_supabase,
                                                      monkeypatch):
    """
    هيدر توقيع فيه محرف غير ASCII لازم يترفض نضيف — مش يطلّع استثناء.

    ⚠️ مشكلتين كانوا متراكبين هنا:
      ١. `hmac.compare_digest` بترمي TypeError على نص غير ASCII،
         والهيدر ده كله متحكّم فيه من المهاجم.
      ٢. التحقق كان **جوه** `try/except` بيرجّع **200** لميتا
         (عشان ميتا ماتعيدش الإرسال). فالاستثناء كان بيتحوّل لرد
         نجاح — يعني هيدر مشوّه **بيعدّي**.

    `é` مختارة عن قصد: latin-1 فبتعدّي من ترميز الهيدرز في werkzeug،
    وغير ASCII فبتوصل للمقارنة وتكشف السلوك.
    """
    # ⚠️ الويبهوك اتنقل لـ`modules/ads.py` وبيقرا FB_APP_SECRET من هناك.
    # الباتش على `app` كان هيعدّي من غير ما يغيّر أي حاجة.
    import modules.ads as app_mod
    monkeypatch.setattr(app_mod, 'FB_APP_SECRET', 's3cret')
    res = client.post('/webhook/facebook', json={'entry': []},
                      headers={'X-Hub-Signature-256': 'sha256=caf\xe9'})
    assert res.status_code == 403, (
        f'رد بـ{res.status_code} بدل 403 — '
        'الهيدر المشوّه لسه بيطلّع استثناء أو بيعدّي.'
    )


# ─── سترايب ──────────────────────────────────────────────────────

def test_stripe_rejects_when_secret_missing(client, fake_supabase,
                                            monkeypatch):
    """
    ⚠️ الأخطر في التلاتة.

    كان `return True  # dev mode: accept unsigned` — يعني الطلب ده
    بالظبط كان بيكتب اشتراك مفعّل لأي شركة، ببلاش.
    """
    monkeypatch.delenv('STRIPE_WEBHOOK_SECRET', raising=False)
    res = client.post('/api/billing/webhooks/stripe', json={
        'id': 'evt_fake',
        'type': 'customer.subscription.created',
        'data': {'object': {
            'id': 'sub_fake',
            'metadata': {'organization_id': 'victim-org'},
            'status': 'active',
        }},
    })
    assert res.status_code == 400, (
        f'سترايب رد بـ{res.status_code} من غير سر — '
        'الخطط المدفوعة لسه بتتوزّع ببلاش.'
    )


def test_stripe_rejects_wrong_signature(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', 'whsec_x')
    res = client.post('/api/billing/webhooks/stripe',
                      json={'id': 'evt_1', 'type': 'ping'},
                      headers={'Stripe-Signature': 't=1,v1=deadbeef'})
    assert res.status_code == 400


def test_stripe_accepts_valid_signature(client, fake_supabase, monkeypatch):
    secret = 'whsec_x'
    monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', secret)
    body = json.dumps({'id': 'evt_ok', 'type': 'ping'})
    ts = '1700000000'
    sig = hmac.new(secret.encode(), f'{ts}.{body}'.encode(),
                   hashlib.sha256).hexdigest()
    res = client.post(
        '/api/billing/webhooks/stripe',
        data=body,
        content_type='application/json',
        headers={'Stripe-Signature': f't={ts},v1={sig}'},
    )
    assert res.status_code != 400, 'التوقيع الصح اترفض'


# ─── حارس ضد الرجوع ──────────────────────────────────────────────

@pytest.mark.parametrize('needle', [
    'dev mode: accept unsigned',
    'if WHATSAPP_APP_SECRET:',
    'if FB_APP_SECRET:',
])
def test_fail_open_patterns_are_gone(needle):
    """
    الأنماط الحرفية دي مالهاش مكان في الكود.

    فحص نصي بسيط عن قصد: النمط ده رجع مرتين قبل كده في مواضع
    مختلفة، والاختبار السلوكي فوق بيغطي المسارات التلاتة الحالية
    بس — ده بيغطي إعادة كتابتها بنفس الشكل.
    """
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    hits = []
    for path in [root / 'app.py', *sorted((root / 'modules').glob('*.py'))]:
        for num, line in enumerate(
                path.read_text(encoding='utf-8').splitlines(), 1):
            if line.strip().startswith('#'):
                continue                       # تعليق شارح
            if needle in line:
                hits.append(f'{path.name}:{num}')
    assert not hits, f'نمط الفشل المفتوح {needle!r} رجع في: {hits}'
