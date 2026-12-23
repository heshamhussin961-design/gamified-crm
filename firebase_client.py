"""
📲 Firebase Cloud Messaging (FCM) client for native push notifications.
===================================================================
Uses the official firebase-admin SDK to send notifications to mobile devices.
Fails gracefully when the Firebase service account JSON is missing or invalid,
allowing the rest of the CRM to function normally.

Env vars:
  FIREBASE_SERVICE_ACCOUNT_JSON  -- Path to firebase service account JSON file
"""

import logging
import os

logger = logging.getLogger('alsaeb.firebase')

_initialized = False
firebase_admin = None
credentials = None
messaging = None


def init_firebase() -> bool:
    """Initializes the Firebase Admin SDK. Returns True if successful."""
    global _initialized, firebase_admin, credentials, messaging

    if _initialized:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
    except ImportError:
        logger.warning("firebase-admin package is missing. Run pip install firebase-admin")
        return False

    cred_path = os.getenv('FIREBASE_SERVICE_ACCOUNT_JSON', '').strip()
    if not cred_path:
        # Silently skip if not configured (standard fail-gracefully pattern)
        return False

    if not os.path.exists(cred_path):
        logger.warning(f"FIREBASE_SERVICE_ACCOUNT_JSON path does not exist: {cred_path}")
        return False

    try:
        # Check if already initialized by another module
        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)
        _initialized = True
        logger.info("Firebase Admin initialized successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize Firebase Admin: {e}")
        return False


def send_fcm_push(device_token: str, title: str, body: str, data: dict | None = None) -> dict:
    """إرسال إشعار للموبايل عبر Firebase Cloud Messaging (FCM).

    Returns a status dict: {'ok': True, 'message_id': ...} or {'ok': False, 'error': ...}
    """
    if not init_firebase():
        return {'ok': False, 'skipped': True, 'reason': 'firebase_not_configured'}

    if not device_token:
        return {'ok': False, 'error': 'missing_device_token'}

    try:
        # Prepare payload
        payload = data or {}
        # Ensure all values in the data dictionary are strings (FCM requirement)
        string_payload = {str(k): str(v) for k, v in payload.items() if v is not None}

        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            data=string_payload,
            token=device_token,
            android=messaging.AndroidConfig(priority='high', notification=messaging.AndroidNotification(
                channel_id='alsaeb_leads', sound='default')),
        )
        # Send message to the specified registration token
        response = messaging.send(message)
        return {'ok': True, 'message_id': response}
    except Exception as e:
        logger.error('FCM send failed (%s)', type(e).__name__)
        if type(e).__name__ == 'UnregisteredError':
            return {'ok': False, 'error': str(e), 'unregistered': True}
        return {'ok': False, 'error': str(e)}


# ═══════════════════════════════════════════════════════════════════
#  خدمة Expo للإشعارات — المسار الجديد
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ ليه مسار تاني بدل Firebase لوحده؟
#
#  التطبيق كان بياخد توكن المنصة الأصلي: FCM على أندرويد ✅، وAPNs
#  على iOS ❌ — و`send_fcm_push` بيرفض توكن APNs بـ
#  `Invalid registration token`. يعني إشعارات iOS مكانتش هتشتغل خالص.
#
#  الحل الأول كان `@react-native-firebase/messaging` في التطبيق عشان
#  يجيب توكن FCM على iOS كمان. **وقع في البناء ٤ مرات** — المكتبة
#  مش بتتجمّع مع Expo SDK 54 (٣ تقارير باگ مفتوحة عند Expo وعند
#  react-native-firebase).
#
#  خدمة Expo بتحل ده من غير أي مكتبة native في التطبيق: بتاخد التوكن
#  وتوصّله لـAPNs أو FCM حسب الجهاز.
#
#  ─── ليه المساران مع بعض مش واحد؟ ───
#
#  في القاعدة **٤ توكنات أندرويد قديمة** بشكل FCM، مسجّلة من نسخة
#  التطبيق الحالية اللي على أجهزة الفريق. لو شلنا مسار Firebase،
#  الأجهزة دي بتقف عن استقبال الإشعارات لحد ما كل واحد يحدّث
#  التطبيق — وده ممكن ياخد أسابيع.
#
#  `send_push` بيفرّق بالشكل: التوكن اللي بيبدأ بـ`ExponentPushToken[`
#  يروح لـExpo، وأي حاجة تانية تفضل على Firebase. فالقديم والجديد
#  شغّالين في نفس الوقت من غير ما حد يعمل حاجة.

import json as _json
import urllib.error as _urlerror
import urllib.request as _urlrequest

EXPO_PUSH_URL = 'https://exp.host/--/api/v2/push/send'
_EXPO_PREFIX = 'ExponentPushToken['
_EXPO_TIMEOUT = 10


def is_expo_token(token: str) -> bool:
    """هل ده توكن من خدمة Expo؟ الشكل: ExponentPushToken[xxxxxxxx]"""
    return bool(token) and str(token).startswith((_EXPO_PREFIX, 'ExpoPushToken['))


def send_expo_push(device_token: str, title: str, body: str,
                   data: dict | None = None) -> dict:
    """
    إرسال إشعار عبر خدمة Expo.

    بيرجّع نفس شكل `send_fcm_push` بالظبط عشان اللي بينده مايفرقش.

    ⚠️ Expo بترجّع **200 حتى لما الإرسال يفشل** — الفشل بيبقى جوّه
    الجسم في `data.status == 'error'`. الاكتفاء بفحص كود HTTP معناه
    إن كل إشعار «ينجح» وإحنا مش عارفين إنه مش بيوصل.
    """
    if not device_token:
        return {'ok': False, 'error': 'missing_device_token'}

    payload = {
        'to': device_token,
        'title': title,
        'body': body,
        'sound': 'default',
        # القيم لازم تبقى نصوص — نفس شرط FCM، وبيوحّد الشكل للتطبيق
        'data': {str(k): str(v) for k, v in (data or {}).items() if v is not None},
        # لازم تطابق القناة اللي التطبيق بيعملها في `lib/push.js`،
        # وإلا أندرويد بيستخدم القناة الافتراضية وبيتجاهل الأولوية.
        'channelId': 'alsaeb_leads',
    }

    req = _urlrequest.Request(
        EXPO_PUSH_URL,
        data=_json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
        method='POST',
    )

    try:
        with _urlrequest.urlopen(req, timeout=_EXPO_TIMEOUT) as res:
            out = _json.loads(res.read().decode('utf-8'))
    except _urlerror.HTTPError as e:
        logger.error('Expo push HTTP %s', e.code)
        return {'ok': False, 'error': f'http_{e.code}'}
    except Exception as e:
        logger.error('Expo push connection failed (%s)', type(e).__name__)
        return {'ok': False, 'error': str(e)}

    ticket = (out or {}).get('data') or {}
    if isinstance(ticket, list):
        ticket = ticket[0] if ticket else {}

    if ticket.get('status') == 'error':
        # `DeviceNotRegistered` معناها المستخدم شال التطبيق أو التوكن
        # خلص — اللي بينده يقدر يمسحه من الجدول.
        code = (ticket.get('details') or {}).get('error')
        logger.warning('Expo push مرفوض: %s (%s)', ticket.get('message'), code)
        return {'ok': False, 'error': code or ticket.get('message') or 'expo_error'}

    if ticket.get('status') != 'ok' or not ticket.get('id'):
        return {'ok': False, 'error': 'invalid_provider_response'}
    return {'ok': True, 'message_id': ticket['id']}


def send_push(device_token: str, title: str, body: str,
              data: dict | None = None) -> dict:
    """
    الباب الوحيد للإرسال — بيوجّه للخدمة الصح حسب شكل التوكن.

    استخدم ده بدل `send_fcm_push` في أي كود جديد.
    """
    # ⚠️ المعاملات بالاسم مش بالترتيب: `send_fcm_push` بتتراقب في
    # `test_push_sentry.py` بتوقّع أسماء، والتمرير بالترتيب بيكسره
    # من غير ما يكون فيه أي عطل حقيقي. والاسم أوضح على أي حال —
    # `send(tok, a, b, c)` مش بتقول مين فيهم العنوان ومين النص.
    if is_expo_token(device_token):
        return send_expo_push(device_token=device_token, title=title,
                              body=body, data=data)
    return send_fcm_push(device_token=device_token, title=title,
                         body=body, data=data)
