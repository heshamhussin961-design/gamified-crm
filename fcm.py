import os, logging
logger = logging.getLogger('alsaeb')
_enabled = False
def init_fcm():
    global _enabled
    cred_path = (os.getenv('FIREBASE_CREDENTIALS') or '').strip()
    if not cred_path or not os.path.exists(cred_path):
        logger.info('FCM disabled (FIREBASE_CREDENTIALS not set)'); return
    try:
        import firebase_admin
        from firebase_admin import credentials
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(cred_path))
        _enabled = True; logger.info('FCM enabled')
    except Exception as e:
        logger.warning('FCM init failed: %s', e)
def send_fcm(tokens, title, body, data=None):
    if not _enabled or not tokens: return
    try:
        from firebase_admin import messaging
    except Exception:
        return
    for t in tokens:
        try:
            messaging.send(messaging.Message(
                token=t,
                notification=messaging.Notification(title=title, body=body),
                data={k: str(v) for k, v in (data or {}).items()},
                android=messaging.AndroidConfig(priority='high',
                    notification=messaging.AndroidNotification(sound='default', channel_id='alsaeb_leads')),
            ))
        except Exception as e:
            logger.warning('FCM send failed: %s', e)
