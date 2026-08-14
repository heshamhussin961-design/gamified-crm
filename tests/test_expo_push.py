"""
توجيه الإشعارات: خدمة Expo + Firebase في نفس الوقت.

**السياق:**
التطبيق كان بياخد توكن المنصة الأصلي — FCM على أندرويد وAPNs على
iOS — والسيرفر بيبعت بـFirebase اللي بيرفض توكن APNs. يعني إشعارات
iOS مكانتش هتشتغل خالص.

الحل الأول (`@react-native-firebase/messaging`) وقع في البناء ٤ مرات
لأنه مش بيتجمّع مع Expo SDK 54. فاتحوّلنا لخدمة Expo — من غير أي
مكتبة native.

⚠️ **والمساران شغّالين مع بعض عن قصد:** في القاعدة ٤ توكنات أندرويد
قديمة بشكل FCM. لو شلنا مسار Firebase، الأجهزة دي بتقف عن استقبال
الإشعارات لحد ما كل واحد يحدّث التطبيق — وده ممكن ياخد أسابيع.
"""

import json

import firebase_client


class _Resp:
    """رد وهمي من urlopen — بيدعم `with`."""

    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode('utf-8')

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# ─── التمييز بين التوكنات ─────────────────────────────────────────

def test_expo_token_is_recognised():
    assert firebase_client.is_expo_token('ExponentPushToken[abc123]')


def test_fcm_token_is_not_mistaken_for_expo():
    """
    توكن FCM طوله ١٤٠+ حرف ومفيهوش أقواس. لو اتحسب Expo بالغلط،
    الـ٤ أجهزة الشغّالة دلوقتي بتقف.
    """
    fcm = 'dGVzdA:APA91bF' + 'x' * 120
    assert not firebase_client.is_expo_token(fcm)


def test_empty_token_is_not_expo():
    assert not firebase_client.is_expo_token('')
    assert not firebase_client.is_expo_token(None)


# ─── التوجيه ──────────────────────────────────────────────────────

def test_expo_token_goes_to_expo(monkeypatch):
    seen = {}
    monkeypatch.setattr(firebase_client, 'send_expo_push',
                        lambda *a, **k: seen.setdefault('expo', True) or {'ok': True})
    monkeypatch.setattr(firebase_client, 'send_fcm_push',
                        lambda *a, **k: seen.setdefault('fcm', True) or {'ok': True})

    firebase_client.send_push('ExponentPushToken[xyz]', 'عنوان', 'نص')
    assert seen.get('expo') and not seen.get('fcm')


def test_fcm_token_goes_to_firebase(monkeypatch):
    """⚠️ لو ده وقع، الأجهزة الشغّالة دلوقتي بتقف عن الإشعارات."""
    seen = {}
    monkeypatch.setattr(firebase_client, 'send_expo_push',
                        lambda *a, **k: seen.setdefault('expo', True) or {'ok': True})
    monkeypatch.setattr(firebase_client, 'send_fcm_push',
                        lambda *a, **k: seen.setdefault('fcm', True) or {'ok': True})

    firebase_client.send_push('dGVzdA:APA91bFxxxxx', 'عنوان', 'نص')
    assert seen.get('fcm') and not seen.get('expo')


# ─── الإرسال عبر Expo ─────────────────────────────────────────────

def test_successful_send(monkeypatch):
    monkeypatch.setattr(firebase_client._urlrequest, 'urlopen',
                        lambda *a, **k: _Resp({'data': {'status': 'ok', 'id': 'tk-1'}}))
    res = firebase_client.send_expo_push('ExponentPushToken[a]', 'ت', 'ن')
    assert res['ok'] and res['message_id'] == 'tk-1'


def test_error_inside_a_200_response_is_a_failure(monkeypatch):
    """
    ⚠️ **أخطر حالة في الملف ده.**

    Expo بترجّع **200 حتى لما الإرسال يفشل** — الفشل جوّه الجسم في
    `data.status == 'error'`. لو اكتفينا بفحص كود HTTP، كل إشعار
    «هينجح» وإحنا مش عارفين إنه مش بيوصل، ومحدش هيلاحظ غير لما
    مندوب يقول «مجاليش تنبيه من أسبوع».
    """
    monkeypatch.setattr(
        firebase_client._urlrequest, 'urlopen',
        lambda *a, **k: _Resp({'data': {
            'status': 'error',
            'message': 'device not registered',
            'details': {'error': 'DeviceNotRegistered'},
        }}))
    res = firebase_client.send_expo_push('ExponentPushToken[a]', 'ت', 'ن')
    assert res['ok'] is False
    assert res['error'] == 'DeviceNotRegistered'


def test_list_shaped_response_is_handled(monkeypatch):
    """Expo بترجّع `data` أحيانًا كقايمة وأحيانًا ككائن."""
    monkeypatch.setattr(firebase_client._urlrequest, 'urlopen',
                        lambda *a, **k: _Resp({'data': [{'status': 'ok', 'id': 'tk-2'}]}))
    res = firebase_client.send_expo_push('ExponentPushToken[a]', 'ت', 'ن')
    assert res['ok'] and res['message_id'] == 'tk-2'


def test_network_failure_does_not_raise(monkeypatch):
    """عطل الشبكة مايوقّعش المسار اللي بينده — بيرجّع فشل بهدوء."""
    def boom(*a, **k):
        raise OSError('الشبكة مقطوعة')

    monkeypatch.setattr(firebase_client._urlrequest, 'urlopen', boom)
    res = firebase_client.send_expo_push('ExponentPushToken[a]', 'ت', 'ن')
    assert res['ok'] is False and res['error']


def test_missing_token_fails_fast():
    assert firebase_client.send_expo_push('', 'ت', 'ن')['ok'] is False


# ─── شكل الحمولة ──────────────────────────────────────────────────

def test_payload_shape(monkeypatch):
    """
    تلات حاجات لازم تبقى في الحمولة:
      • `channelId` يطابق القناة اللي التطبيق بيعملها، وإلا أندرويد
        بيستخدم الافتراضية ويتجاهل الأولوية العالية
      • قيم `data` نصوص — نفس شرط FCM، فالتطبيق بيقراها بنفس الشكل
      • `to` هو التوكن
    """
    captured = {}

    def fake(req, *a, **k):
        captured.update(json.loads(req.data.decode('utf-8')))
        return _Resp({'data': {'status': 'ok', 'id': 'x'}})

    monkeypatch.setattr(firebase_client._urlrequest, 'urlopen', fake)
    firebase_client.send_expo_push(
        'ExponentPushToken[a]', 'عنوان', 'نص', {'url': '/leads', 'n': 5})

    assert captured['to'] == 'ExponentPushToken[a]'
    assert captured['channelId'] == 'alsaeb_leads'
    assert captured['data'] == {'url': '/leads', 'n': '5'}, 'القيم لازم تبقى نصوص'


def test_none_values_are_dropped(monkeypatch):
    """`None` في الحمولة بيبقى نص 'None' لو مااتشالش — ودي بتوصل للتطبيق."""
    captured = {}

    def fake(req, *a, **k):
        captured.update(json.loads(req.data.decode('utf-8')))
        return _Resp({'data': {'status': 'ok'}})

    monkeypatch.setattr(firebase_client._urlrequest, 'urlopen', fake)
    firebase_client.send_expo_push('ExponentPushToken[a]', 'ت', 'ن',
                                   {'url': '/x', 'lead': None})
    assert 'lead' not in captured['data']
