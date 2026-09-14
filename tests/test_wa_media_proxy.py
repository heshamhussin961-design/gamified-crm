"""
وسائط الواتساب من الجيتواي.

⚠️ الباج: الجيتواي كان بيبني الرابط كـ
`http://localhost:8088/media/<file>` وبيتخزّن كده في القاعدة
وبيترسم في الواجهة.

جوّه دوكر `localhost` معناها **الكونتينر اللي بيقرا الرابط** — يعني
كونتينر فلاسك، مش الجيتواي. والمنفذ مربوط على 127.0.0.1 أصلاً،
فمتصفح المستخدم عمره ما كان هيوصله.

أثرين:
  ١. كل صور ومستندات الواتساب مكسورة في العرض.
  ٢. تفريغ الرسايل الصوتية وقراءة الـCV **ماشتغلوش ولا مرة** —
     و**في صمت**: `r.ok` كاذبة → `data=None` → رجوع نص فاضي.
     والـfallback لـ`download_media` ماكانش بيشتغل لأنه مشروط بإن
     `media_url` تكون فاضية، وهي مش فاضية — هي غلط.

دلوقتي: الجيتواي بيبعت مسار نسبي، وفلاسك (اللي عارف
`WA_GATEWAY_URL`) بيركّب العنوان ويبعت سر الجيتواي.
"""

import pytest


# ─── تحويل الرابط للبروكسي ───────────────────────────────────────

def test_gateway_path_becomes_a_proxy_url():
    from modules.messaging import _wa_media_proxy_url
    assert _wa_media_proxy_url('/media/ABC123.ogg') == '/api/wa/media/ABC123.ogg'


def test_legacy_absolute_localhost_url_is_normalised():
    """الصفوف القديمة في القاعدة فيها العنوان المكسور — بناخد الاسم منه."""
    from modules.messaging import _wa_media_proxy_url
    assert _wa_media_proxy_url(
        'http://localhost:8088/media/ABC.jpeg') == '/api/wa/media/ABC.jpeg'


def test_empty_media_stays_empty():
    from modules.messaging import _wa_media_proxy_url
    assert _wa_media_proxy_url(None) is None
    assert _wa_media_proxy_url('') is None


# ─── البروكسي ────────────────────────────────────────────────────

def test_proxy_requires_authentication(client, fake_supabase):
    """الجيتواي مش مكشوف — البروكسي هو البوابة، ولازم يكون موثّق."""
    res = client.get('/api/wa/media/x.jpeg')
    assert res.status_code == 401


def test_proxy_streams_the_file(client, fake_supabase, monkeypatch):
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media', lambda p: b'\xff\xd8\xffDATA')
    res = client.get('/api/wa/media/x.jpeg',
                     headers={'Authorization': 'Bearer t'})
    assert res.status_code == 200
    assert res.data == b'\xff\xd8\xffDATA'
    assert res.headers['Content-Type'].startswith('image/jpeg')


def test_proxy_sets_hardening_headers(client, fake_supabase, monkeypatch):
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media', lambda p: b'x')
    res = client.get('/api/wa/media/x.jpeg',
                     headers={'Authorization': 'Bearer t'})
    assert res.headers['X-Content-Type-Options'] == 'nosniff'
    assert "default-src 'none'" in res.headers['Content-Security-Policy']


def test_unknown_type_is_forced_to_download(client, fake_supabase, monkeypatch):
    """نوع مش معروف مايتعرضش في المتصفح — ينزل كملف."""
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media', lambda p: b'x')
    res = client.get('/api/wa/media/x.weird',
                     headers={'Authorization': 'Bearer t'})
    assert res.headers.get('Content-Disposition') == 'attachment'


def test_missing_file_is_404(client, fake_supabase, monkeypatch):
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media', lambda p: None)
    res = client.get('/api/wa/media/gone.jpeg',
                     headers={'Authorization': 'Bearer t'})
    assert res.status_code == 404


@pytest.mark.parametrize('bad', ['..%2Fetc%2Fpasswd', 'a%5Cb.jpeg'])
def test_proxy_rejects_traversal_attempts(client, fake_supabase, monkeypatch,
                                          bad):
    import wa_gateway
    called = []
    monkeypatch.setattr(wa_gateway, 'fetch_media',
                        lambda p: called.append(p) or b'x')
    res = client.get(f'/api/wa/media/{bad}',
                     headers={'Authorization': 'Bearer t'})
    assert res.status_code == 400, f'{bad!r} عدّى'
    assert not called, 'الطلب راح للجيتواي قبل ما يتفحص'


# ─── سحب الوسائط للسيرفر ─────────────────────────────────────────

def test_fetch_media_sends_the_gateway_secret(monkeypatch):
    """
    `/media` بقى تحت حارس السر في الجيتواي — من غير الهيدر بياخد 401.
    """
    import wa_gateway
    seen = {}

    class _R:
        ok = True
        content = b'ok'

    def fake_get(url, headers=None, timeout=None):
        seen['url'] = url
        seen['headers'] = headers or {}
        return _R()

    monkeypatch.setattr(wa_gateway, 'GATEWAY_URL', 'http://wa-gateway:8088')
    monkeypatch.setattr(wa_gateway, 'GATEWAY_SECRET', 's3cret')
    monkeypatch.setattr(wa_gateway.requests, 'get', fake_get)

    assert wa_gateway.fetch_media('/media/a.ogg') == b'ok'
    assert seen['url'] == 'http://wa-gateway:8088/media/a.ogg'
    assert seen['headers'].get('X-Gateway-Secret') == 's3cret'


def test_bot_transcription_uses_the_gateway_not_raw_requests(monkeypatch):
    """
    ⚠️ الانحدار: كان `requests.get(media['media_url'])` على عنوان
    مطلق مكسور، وبيفشل في صمت.
    """
    import bot_agents
    used = {}

    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media',
                        lambda p: used.setdefault('path', p) or b'AUDIO')

    import ai_client
    monkeypatch.setattr(ai_client, 'transcribe_audio_detailed',
                        lambda data, mime: {'text': 'النص', 'unclear': False}, raising=False)

    out = bot_agents._transcribe_media(
        {'media_url': '/media/a.ogg', 'media_id': 'm1',
         'mime_type': 'audio/ogg'})
    assert out['text'] == 'النص'
    assert used.get('path') == '/media/a.ogg'


def test_bot_falls_back_to_meta_when_gateway_has_nothing(monkeypatch):
    """
    الـfallback كان **ميت**: مشروط بإن `media_url` تكون فاضية، وهي
    كانت دايماً مليانة بعنوان غلط. دلوقتي بيشتغل على الفشل.
    """
    import bot_agents
    import wa_gateway
    monkeypatch.setattr(wa_gateway, 'fetch_media', lambda p: None)

    import whatsapp_client
    monkeypatch.setattr(whatsapp_client, 'download_media',
                        lambda mid: b'FROM_META')

    import ai_client
    monkeypatch.setattr(ai_client, 'transcribe_audio_detailed',
                        lambda data, mime: {'text': 'meta' if data == b'FROM_META' else '',
                                            'unclear': False},
                        raising=False)

    out = bot_agents._transcribe_media(
        {'media_url': '/media/a.ogg', 'media_id': 'm1'})
    assert out['text'] == 'meta', 'الـfallback لسه ميت'
