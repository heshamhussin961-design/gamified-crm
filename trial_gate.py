"""
فترة التجربة: عدّاد تنازلي، وبعدها النظام بيقفل وبتظهر شاشة تواصل.

**ليه في السيرفر مش في الواجهة بس:** شاشة في المتصفح بتتقفل بـF12 في
ثانيتين. القفل الحقيقي هنا — بعد الميعاد أي نداء API بيرجّع 402 ومعاه
أرقام التواصل، فالواجهة بتعرض الشاشة والبيانات مابتخرجش.

⚠️ **البيانات مابتتمسحش ومابتتقفلش.** النظام بيتوقف عن الخدمة بس؛ أول
ما الميعاد يتمدّ (تعديل `trial` في الإعدادات) كل حاجة بترجع زي ما هي.

⚠️ **حساب الدعم بيفضل داخل** (`bypass_emails`) — عشان اللي هيمدّد
الاشتراك يقدر يدخل يعمله. من غير الاستثناء ده القفل بيقفلنا إحنا كمان.

الإعداد في `app_settings` تحت مفتاح `trial`:

    {"starts_at": "2026-09-20T20:00:00Z",   // بداية ظهور العدّاد
     "ends_at":   "2026-09-25T10:00:00Z",   // نهاية التجربة (UTC)
     "company": "BARQ 360",
     "whatsapp": "+971581026759",
     "phone": "+971555377823",
     "bypass_emails": ["support@skykeys.barq360.ae"]}
"""
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

SETTING_KEY = 'trial'
# المسارات اللي لازم تفضل شغّالة بعد القفل: الدخول، الإعدادات العامة،
# شاشة التجربة نفسها، وفحوصات الصحة (عشان الكونتينر مايتعلّمش مريض).
OPEN_PREFIXES = ('/api/config', '/api/trial', '/api/health', '/api/build',
                 '/api/auth', '/api/_clientlog')


def _parse(value):
    if not value:
        return None
    text = str(value).strip().replace('Z', '+00:00')
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        logger.warning('تاريخ تجربة مش مفهوم: %r', value)
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def config() -> dict:
    try:
        from core import get_setting
        cfg = get_setting(SETTING_KEY, None)
    except Exception:
        logger.warning('قراءة إعداد التجربة فشلت', exc_info=True)
        return {}
    return cfg if isinstance(cfg, dict) else {}


def status(now=None) -> dict:
    """حالة التجربة — أرقام التواصل جوّاها عشان الواجهة تعرضها وقت القفل."""
    cfg = config()
    ends = _parse(cfg.get('ends_at'))
    starts = _parse(cfg.get('starts_at'))
    now = now or datetime.now(timezone.utc)
    if not ends:
        return {'enabled': False, 'expired': False, 'show_countdown': False}
    left = int((ends - now).total_seconds())
    return {
        'enabled': True,
        'expired': left <= 0,
        # العدّاد بيظهر من يوم البداية بس — قبل كده مفيش داعي يشغل بال حد
        'show_countdown': left > 0 and (starts is None or now >= starts),
        'seconds_left': max(0, left),
        'ends_at': ends.isoformat(),
        'starts_at': starts.isoformat() if starts else None,
        'company': cfg.get('company') or 'BARQ 360',
        'whatsapp': cfg.get('whatsapp') or '',
        'phone': cfg.get('phone') or '',
        'message': cfg.get('message') or '',
    }


def is_bypassed(email: str | None) -> bool:
    if not email:
        return False
    allowed = [str(e).strip().lower() for e in (config().get('bypass_emails') or [])]
    return email.strip().lower() in allowed


def blocked_response(state: dict):
    """رد موحّد بعد القفل — الواجهة بتقرا `code` وتفتح الشاشة."""
    from flask import jsonify
    resp = jsonify({
        'status': 'error',
        'code': 'trial_expired',
        'message': (state.get('message')
                    or 'انتهت فترة التجربة. تواصل مع '
                    + (state.get('company') or 'BARQ 360') + ' لتفعيل النظام.'),
        'trial': {k: state.get(k) for k in ('company', 'whatsapp', 'phone', 'ends_at')},
        'timestamp': datetime.utcnow().isoformat(),
    })
    resp.status_code = 402      # Payment Required — أوضح من 403 في اللوج
    return resp
