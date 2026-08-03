"""
بوابة الواتساب — الفشل لازم يبان.

⚠️ **البق:** `wa_gateway` مصمّم إنه يفشل بهدوء (بيرجّع
`{'ok': False, ...}` بدل ما يرمي استثناء) عشان النظام يفضل شغّال
من غير واتساب. ده تصميم صح — **بس نتيجته كانت بتترمي**.

فلما البوابة مش شغّالة:
  • الحساب بيتعمل في قاعدة البيانات بحالة «جاري الربط»
  • مفيش جلسة بدأت في الجيتواي
  • الواجهة تفضل تسأل عن QR **للأبد**
  • والمستخدم قاعد يبصّ على «جاري الربط» ومش عارف إن فيه حاجة واقفة

الفشل الهادي لازم يفضل هادي **للنظام**، بس مسموع **للمستخدم**.
"""


def _auth():
    return {'Authorization': 'Bearer fake-token'}


def test_create_account_reports_gateway_failure(client, admin_supabase,
                                                monkeypatch):
    """لو البوابة مش شغّالة، الرد لازم يقول كده صراحة."""
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'start_session',
                        lambda _id: {'ok': False,
                                     'reason': 'gateway_not_configured'})
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    res = client.post('/api/wa/accounts', json={'label': 'مبيعات'},
                      headers=_auth())
    assert res.status_code == 200
    body = res.get_json()
    assert body['data'].get('gateway_error') == 'gateway_not_configured'
    assert 'مش شغّالة' in body['message']


def test_create_account_succeeds_when_gateway_is_up(client, admin_supabase,
                                                    monkeypatch):
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'start_session', lambda _id: {'ok': True})
    admin_supabase.set_table_default('wa_accounts', [{'id': 'acc-1'}])
    body = client.post('/api/wa/accounts', json={'label': 'مبيعات'},
                       headers=_auth()).get_json()
    assert 'gateway_error' not in body['data']
    assert 'امسح' in body['message']


def test_reconnect_fails_loudly(client, admin_supabase, monkeypatch):
    """
    «إعادة الاتصال» كانت بترجّع نجاح دايماً — حتى والبوابة ميتة.
    رسالة نجاح كاذبة بتخلّي المستخدم يستنى حاجة مش جاية.
    """
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'start_session',
                        lambda _id: {'ok': False, 'error': 'connection refused'})
    res = client.post('/api/wa/accounts/acc-1/reconnect', headers=_auth())
    assert res.status_code == 503
    assert 'مش مستجيبة' in res.get_json()['message']


def test_gateway_helpers_never_raise():
    """
    النظام لازم يفضل شغّال من غير واتساب — دي القاعدة الأصلية
    وهي صح. الاختبار ده بيحرسها عشان الإصلاح مايقلبهاش.
    """
    import wa_gateway
    for fn, args in ((wa_gateway.start_session, ('x',)),
                     (wa_gateway.get_qr, ('x',)),
                     (wa_gateway.logout, ('x',))):
        out = fn(*args)
        assert isinstance(out, dict)
        assert 'ok' in out


# ══════════════════════════════════════════════════════════════
#  السبب الجذري — العنوان في القوالب
# ══════════════════════════════════════════════════════════════

def _read(name):
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return open(os.path.join(root, name), encoding='utf-8').read()


def test_service_urls_are_not_localhost():
    """
    ⚠️ **السبب الجذري للعطل**، وكان مكتوب في المشروع نفسه:

    `env.example` كان فيه `WA_GATEWAY_URL=http://localhost:8088`.
    جوّه كونتينر، `localhost` معناها **الكونتينر نفسه** — فلاسك
    كان بيدق على نفسه على منفذ ٨٠٨٨ ومايلاقيش حاجة.

    النتيجة: ربط الواتساب ماشتغلش **ولا مرة** من يوم النشر. وأي
    نشر جديد كان هيقع في نفس الحفرة — بما فيهم أي عميل يتأجّرله
    النظام.

    الاختبار ده بيمنع رجوع القيمة الغلط في القالب.
    """
    env = _read('env.example')
    for line in env.split('\n'):
        line = line.strip()
        if line.startswith('#') or '=' not in line:
            continue
        key, _, val = line.partition('=')
        if key.strip() in ('LOCAL_POSTGREST_URL', 'LOCAL_PG_DSN',
                           'WA_GATEWAY_URL'):
            assert 'localhost' not in val, (
                f'{key} فيه localhost — جوّه دوكر دي بتشاور على '
                f'الكونتينر نفسه مش على الخدمة')


def test_compose_pins_service_urls():
    """
    العناوين لازم تتحدّد في `docker-compose.yml` كمان — كده الغلط
    يبقى **مستحيل** مش «حاول متغلطش».

    `WA_GATEWAY_URL` كان الوحيد المش متحدّد هناك، فأخد القيمة
    الغلط من `.env`. باقي الخدمات كانت محمية بالصدفة.
    """
    compose = _read('docker-compose.yml')
    # ⚠️ لازم نتجاهل التعليقات: أول نسخة من الفحص ده لقت اسم
    # المتغيّر مذكور في **تعليق** فوق السطر الفعلي وحكمت عليه غلط.
    lines = [ln for ln in compose.split('\n')
             if not ln.strip().startswith('#')]
    for key, host in (('LOCAL_POSTGREST_URL', 'postgrest'),
                      ('LOCAL_PG_DSN', 'postgres'),
                      ('WA_GATEWAY_URL', 'wa-gateway')):
        hits = [ln for ln in lines if ln.strip().startswith(key)]
        assert hits, f'{key} مش متحدّد في docker-compose'
        for ln in hits:
            assert host in ln, f'{key} لازم يشاور على {host}'
            assert 'localhost' not in ln, f'{key} فيه localhost'
