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
        )
        # Send message to the specified registration token
        response = messaging.send(message)
        return {'ok': True, 'message_id': response}
    except Exception as e:
        logger.error(f"FCM send failed for token {device_token[:10]}...: {e}")
        return {'ok': False, 'error': str(e)}
