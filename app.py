"""
🎮 AlSaeb CRM - Flask API Backend
=============================================
API endpoints للتعامل مع النظام

Setup:
  pip install flask flask-cors supabase python-dotenv

Run:
  python app.py
"""

import contextlib
import hashlib
import hmac
import mimetypes
import time
import io
import json
import logging
import math
import os
import queue
import re
import secrets
import threading
from datetime import datetime, timedelta

from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
)
from flask_cors import CORS

# ---- Logging -----------------------------------------------------------------
# Structured logging — set LOG_LEVEL=DEBUG for verbose, LOG_FORMAT=json for ECS-friendly.
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO').upper(),
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
)
logger = logging.getLogger('alsaeb')

from dotenv import load_dotenv
load_dotenv()

try:
    from supabase import Client, create_client  # noqa: F401 — used by db_client
except ImportError:
    logger.error('supabase package missing — run: pip install -r requirements.txt')
    raise

import storage_local
from db_client import init_clients, init_fallback_mode
from lead_upsert import upsert_lead

# ---- Sentry (optional) -------------------------------------------------------
# Activates only if SENTRY_DSN env var is present. Safe to leave unset.
SENTRY_DSN = os.getenv('SENTRY_DSN', '').strip()
_sentry_enabled = False
if SENTRY_DSN:
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(
            dsn=SENTRY_DSN,
            integrations=[FlaskIntegration()],
            traces_sample_rate=float(os.getenv('SENTRY_TRACES_SAMPLE_RATE', '0.1')),
            environment=os.getenv('FLASK_ENV', 'production'),
            release=os.getenv('SENTRY_RELEASE') or os.getenv('GIT_SHA'),
            send_default_pii=False,
        )
        _sentry_enabled = True
        logger.info('Sentry enabled')
    except ImportError:
        logger.warning('SENTRY_DSN set but sentry-sdk not installed — skipping')
    except Exception as e:
        logger.error('Sentry init failed: %s', e)

import ai_client  # noqa: E402
import calendar_client  # noqa: E402
import email_client  # noqa: E402
import ml_scoring  # noqa: E402
import whatsapp_client  # noqa: E402
import trial_gate  # noqa: E402

app = Flask(__name__)

# السقف العام للرفع.
#
# ⚠️ كان فيه تعارض: `storage_local.MAX_SIZES` مكتوب فيه ٢٠ ميجا
# للبروشورات و٥٠ للاستيراد، بينما السقف ده ١٠ — وفلاسك بيرفض عند
# ١٠ **قبل** ما الكود يشوف الطلب أصلاً. فالرقمين دول كانوا إعدادات
# ميتة بتكدب على اللي بيقراها.
#
# الحل إن الفئات تتصلّح لتقول الحقيقة، مش إن السقف يترفع: رفع
# السقف كان هيخلّي **كل** مسار في النظام (مش الرفع بس) يقبل جسم
# ٥٢ ميجا في الذاكرة — توسيع لسطح الحرمان من الخدمة مقابل حد
# ماكانش بيستخدمه أصلاً.
#
# السلوك الفعلي زي ما هو بالظبط. اللي اتغيّر إن الإعداد بقى صادق.
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10MB



# ==================== GEOCODING ====================
import urllib.request, json as _json
def geocode_location(location_text, city='Dubai'):
    """Free geocoding via Nominatim (OpenStreetMap). Returns (lat, lng) or (None, None)."""
    if not location_text:
        return None, None
    try:
        q = f"{location_text}, {city}, UAE"
        url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(q)}&format=json&limit=1"
        req = urllib.request.Request(url, headers={'User-Agent': 'AlSaebCRM/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = _json.loads(resp.read())
            if data:
                return float(data[0]['lat']), float(data[0]['lon'])
    except Exception:
        logger.debug('عطل مكتوم في app.py:108', exc_info=True)
    return None, None

# ====================
# ==================== API Versioning ====================
# Strategy: routes are defined once at /api/<path>. A WSGI middleware rewrites
# /api/v1/<path> → /api/<path> BEFORE Flask routing runs (before_request is too late).
# Unversioned /api/<path> still works but gets a Deprecation header to nudge clients
# toward /api/v1/.
class _APIVersionMiddleware:
    def __init__(self, wsgi_app):
        self._app = wsgi_app

    def __call__(self, environ, start_response):
        path = environ.get('PATH_INFO', '')
        if path.startswith('/api/v1/'):
            environ['PATH_INFO'] = '/api/' + path[len('/api/v1/'):]
            environ['ALSAEB_API_VERSION'] = '1'
            environ['ALSAEB_API_VERSIONED'] = '1'
        return self._app(environ, start_response)


app.wsgi_app = _APIVersionMiddleware(app.wsgi_app)
CURRENT_API_VERSION = '1'

ALLOWED_ORIGINS = [
    'https://al-saeb-crm.online',
    'https://www.al-saeb-crm.online',
    'http://localhost:5000',
    'http://127.0.0.1:5000',
    'https://localhost',        # تطبيق الأندرويد (Capacitor WebView)
    'capacitor://localhost',    # تطبيق iOS مستقبلاً
    'file://',                  # برنامج الويندوز (Electron)
]
CORS(app, origins=ALLOWED_ORIGINS, supports_credentials=True)

# ==================== Database Clients ====================
# Dual-DB architecture: Supabase (auth only) + Local PostgreSQL (all data)
# If LOCAL_POSTGREST_URL is set → split mode; otherwise → fallback to Supabase for everything

SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_KEY')  # Service key للباك إند

if os.getenv('LOCAL_POSTGREST_URL'):
    init_clients()
    from db_client import db, supabase_auth
    supabase = supabase_auth  # backwards compat for auth calls (supabase.auth.*)
    logger.info('Dual-DB mode: Auth→Supabase, Data→Local PostgreSQL')
else:
    init_fallback_mode()
    from db_client import db, supabase_auth
    supabase = supabase_auth
    logger.info('Fallback mode: Everything→Supabase')

# Initialize local file storage
storage_local.init_storage()
import fcm
fcm.init_fcm()

# ==================== GPS / Geofence Config ====================
def _env_num(name: str, default, cast):
    """يقرأ رقم من البيئة بأمان — يتجاهل التعليقات/القيم الفاضية ولا يوقّع السيرفر لو القيمة غلط."""
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.split('#', 1)[0].strip()          # شيل أي تعليق inline
    if not raw or raw == '...':
        return default
    try:
        return cast(raw)
    except (TypeError, ValueError):
        logging.getLogger('alsaeb').warning('قيمة %s غير صالحة (%r) — استخدمنا الافتراضي %s', name, raw, default)
        return default

OFFICE_LAT = _env_num('OFFICE_LAT', 0.0, float)
OFFICE_LNG = _env_num('OFFICE_LNG', 0.0, float)
OFFICE_RADIUS_M = _env_num('OFFICE_RADIUS_METERS', 200, int)
REQUIRE_GPS_CHECKIN = os.getenv('REQUIRE_GPS_CHECKIN', 'false').split('#', 1)[0].strip().lower() == 'true'
# أقصى دقة (نصف قطر الخطأ بالمتر) نقبلها؛ القراءة الأسوأ من كده تُعتبر غير موثوقة
GPS_MAX_ACCURACY_M = _env_num('GPS_MAX_ACCURACY_METERS', 150, int)

# ==================== SMTP Email Config ====================
SMTP_HOST = os.getenv('SMTP_HOST', '')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
SMTP_USER = os.getenv('SMTP_USER', '')
SMTP_PASS = os.getenv('SMTP_PASS', '')
SMTP_FROM = os.getenv('SMTP_FROM', SMTP_USER)


# ─── Haversine distance (metres) between two lat/lng points ───
def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    R = 6_371_000  # Earth radius in metres
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ─── محدّد معدّل بالـ IP للمسارات العامة (اللي مفيهاش تسجيل دخول) ───



def _is_admin_user():
    """هل المستخدم الحالي أدمن؟"""
    try:
        r = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        return (r.data or {}).get('role') in ('admin', 'owner')
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:217)', exc_info=True)
        return False




# ==================== CSRF Protection ====================
# Require X-Requested-With header on state-changing requests (POST/PUT/PATCH/DELETE)
# Browsers block cross-origin custom headers without CORS preflight approval
CSRF_SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}
CSRF_EXEMPT_PATHS = {'/api/_clientlog', '/api/webhooks/whatsapp', '/webhook/facebook', '/webhook/lead/',
                     '/api/billing/webhooks/stripe', '/api/health', '/api/wa/gateway/',
                     '/api/keepalive', '/api/admin/cleanup',
                     # المتصفح بيبعت تقرير الـCSP من غير أي هيدرز مننا،
                     # فحارس الـCSRF كان بيرجّع 403 على كل تقرير. الراوت
                     # مابيكتبش أي حاجة (لوج + 204)، فالإعفاء مابيفتحش سطح هجوم.
                     '/api/csp-report',
                     '/api/bot/followups/run', '/api/bot/outreach/run',
                     '/api/escalations/run',
                     # ⚠️ التلاتة دول بيتندهوا من `/root/alsaeb-cron.sh`
                     # بهيدر `X-Cron-Secret` من غير `Authorization` —
                     # يعني حارس الـCSRF كان بيرجّع 403 قبل ما المسار
                     # يشتغل أصلاً، والكرون بيفشل في صمت. كلهم محميين
                     # بـ CRON_SECRET جوّه، فإعفاء الـCSRF مابيفتحش حاجة.
                     '/api/leads/followup-sweep',
                     '/api/attendance/auto-checkout',
                     '/api/activity/sessions/sweep',
                     '/api/backup/alert',
                     '/api/leads/hot-noreply/run',
                     '/api/reports/weekly-performance/notify',
                     '/api/agent/briefing/notify',
                     '/api/chat/purge'}

@app.before_request
def reset_tenant_context():
    """
    مسح سياق الشركة من الخيط في أول كل طلب.

    ⚠️ ده مش تنظيف تجميلي — هو الحاجز الوحيد بين طلب وطلب.

    عميل PostgREST بتاع الخيط بيمسك توكن الشركة (شوف
    `_LocalDB.set_org`)، وجونيكورن بيعيد استخدام الخيوط. من غير
    المسح ده، طلب مالوش توثيق — أو طلب لمستخدم من شركة تانية —
    بيرث توكن اللي قبله على نفس الخيط ويقرا بياناته.

    بيتسجّل **قبل** `csrf_check` عشان يشتغل قبل أي حاجة تانية.
    """
    with contextlib.suppress(Exception):
        import db_client
        db_client.db.set_org(None)


@app.before_request
def trial_gate_check():
    """
    فترة التجربة خلصت؟ كل نداء API بيرجّع 402 ومعاه أرقام التواصل.

    ⚠️ **القفل هنا مش في الواجهة.** شاشة في المتصفح بتتقفل بـF12 في
    ثانيتين؛ ده بيمنع البيانات نفسها إنها تخرج.

    ⚠️ حساب الدعم مستثنى — هو اللي هيدخل يمدّد الميعاد. من غير كده
    القفل بيقفل علينا الباب اللي هنصلّح منه.
    """
    path = request.path
    if not path.startswith('/api/') or any(path.startswith(x) for x in trial_gate.OPEN_PREFIXES):
        return
    state = trial_gate.status()
    if not state.get('expired'):
        return
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if token:
        with quiet('فحص استثناء التجربة'):
            res = _verify_token_cached(token)
            if res and trial_gate.is_bypassed(getattr(res[1], 'email', None)):
                return
    return trial_gate.blocked_response(state)


@app.before_request
def csrf_check():
    if request.method in CSRF_SAFE_METHODS:
        return
    path = request.path
    if any(path.startswith(p) for p in CSRF_EXEMPT_PATHS):
        return
    # API requests must have Authorization header (JWT) OR X-Requested-With
    if not request.headers.get('Authorization') and not request.headers.get('X-Requested-With'):
        return jsonify({'status': 'error', 'message': 'CSRF check failed'}), 403


# ==================== Asset Versioning ====================
#
# ⚠️ الـ`?v=` كان **بالإيد**: `v=1, v=2, v=3, v=5, v=hc1, v=emp1` —
# وسبعة ملفات من غير أي نسخة خالص.
#
# ومع قاعدة الكاش في `add_security_headers`، الخطأ ده مكلّف:
#   • عليه `?v=` → `immutable, max-age=31536000` (**سنة**)
#   • من غيره   → `max-age=0` (طلب تحقق في كل تحميل صفحة)
#
# يعني تعديل ملف ونسيان بمب الرقم = المستخدم متعلّق على النسخة
# القديمة **سنة كاملة**، والملفات اللي من غير نسخة بتدفع طلب زيادة
# في كل مرة. الاتنين غلط، والاتنين نتيجة إن الرقم بيتكتب بإيد بني آدم.
#
# `asset()` بيشتق النسخة من وقت تعديل الملف: بتتغير لوحدها مع أي
# تعديل، وبتفضل ثابتة من غيره. النسيان بقى مستحيل بدل ما يبقى
# «حاول متنساش».
#
# في الإنتاج `GIT_SHA` (لو موجودة) أرخص: قيمة واحدة لكل إصدار من
# غير أي `stat` على القرص.

_ASSET_VER_CACHE = {}
_ASSET_VER_LOCK = threading.Lock()
_RELEASE_TAG = (os.getenv('GIT_SHA') or os.getenv('SENTRY_RELEASE') or '').strip()[:12]


def asset(path: str) -> str:
    """رابط ملف ثابت ومعاه نسخة مشتقّة تلقائياً."""
    if _RELEASE_TAG:
        return f'{path}?v={_RELEASE_TAG}'
    with _ASSET_VER_LOCK:
        hit = _ASSET_VER_CACHE.get(path)
    if hit:
        return hit
    ver = '0'
    with quiet('قراءة وقت تعديل ملف ثابت', level='debug'):
        rel = path.split('?', 1)[0].lstrip('/')
        if rel.startswith('static/'):
            full = os.path.join(os.path.dirname(os.path.abspath(__file__)), rel)
            ver = str(int(os.path.getmtime(full)))
    out = f'{path}?v={ver}'
    with _ASSET_VER_LOCK:
        _ASSET_VER_CACHE[path] = out
    return out


app.jinja_env.globals['asset'] = asset


# ==================== دمج الأصول ====================
#
# ٤٣ طلب وقت فتح `/admin`، ٣٣ منهم ملفات أصغر من ٥ كيلوبايت. الحجم
# المجموع تافه — بس كل واحد فيهم رحلة ذهاب وعودة، وده اللي بيتحسّ على
# موبايل بشبكة ضعيفة.
#
# `static/bundles.json` هو المصدر الوحيد للقايمة: القالب بيقرا منه
# و`tools/build_assets.py` بيقرا منه. فمستحيل يختلفوا.
#
# لو الحزمة مبنية → تاج واحد. لو لأ → الملفات المنفصلة زي الأول.
# يعني التطوير المحلي شغّال من غير أي خطوة بناء، ونسيان السكربت في
# النشر بيبطّأ الصفحة مابيكسرهاش.

# ⚠️ `quiet` مستورد من core تحت (سطر ~٧٨٣) — بعد النقطة دي. الكود هنا
# بيتنفّذ وقت الاستيراد مش جوّه دالة، فاستخدامه هيرمي NameError.
# try/except عادي هو الصح هنا مش الأداة المشتركة.
_BUNDLES = {}
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'static', 'bundles.json'), encoding='utf-8') as _fh:
        _BUNDLES = {k: v for k, v in json.load(_fh).items() if not k.startswith('_')}
except Exception as _e:
    logging.getLogger('alsaeb').warning('static/bundles.json مش مقروء (%s) — الأصول هتتحمّل منفصلة', _e)


def bundle_files(name):
    """الملفات المنفصلة بترتيبها — للاستخدام لما الحزمة مش مبنية."""
    return _BUNDLES.get(name, {}).get('files', [])


def bundle_ready(name):
    """هل الحزمة اتبنت فعلاً على القرص؟"""
    spec = _BUNDLES.get(name)
    if not spec:
        return False
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       spec['out'].lstrip('/').replace('/', os.sep))
    return os.path.exists(out)


def bundle_out(name):
    return _BUNDLES.get(name, {}).get('out', '')


app.jinja_env.globals['bundle_files'] = bundle_files
app.jinja_env.globals['bundle_ready'] = bundle_ready
app.jinja_env.globals['bundle_out'] = bundle_out


# الصفحات اللي خلاص مافيهاش أي كود inline — دي اللي بتاخد CSP مشدود.
# ⚠️ متضيفش صفحة هنا غير بعد ما تتأكد بـ:
#     node -e "…"  (شوف tools/convert_inline_handlers.js)
# صفحة فيها معالج inline واحد بتقف تمامًا مع الـCSP المشدود.
# ⚠️ `world` و`offer` **مش** هنا وليهم سبب:
#   · world.html فيها `<script type="importmap">` — المواصفة
#     نفسها بتفرض إنه inline، فمينفعش يتنقل لملف.
#   · offer.html فيها بلوك سكربت جوّاه Jinja — القيمة بتتحسب في
#     السيرفر، ونقلها لملف ثابت بيكسرها.
# الاتنين اتنضّفوا من سمات on…= خلاص (صفر)، فاللي ناقص هو ده بس.
_CSP_STRICT_PATHS = ('/admin', '/privacy', '/map', '/skills',
                     '/', '/landing', '/pricing')


def _csp_strict(path: str) -> bool:
    return path.rstrip('/') in _CSP_STRICT_PATHS or path.startswith('/admin/')


@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    if request.is_secure:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'

    # ── Content-Security-Policy ──
    # النطاقات دي مستخرجة من اللي الواجهات بتحمّل منه فعلاً
    # (Tailwind، Supabase، Leaflet، الخطوط، بلاطات الخرائط).
    # 'unsafe-inline' و'unsafe-eval' مطلوبين لأن مفيش خطوة بناء:
    # Tailwind CDN بيولّد ستايل وقت التشغيل، والواجهات فيها
    # سكربتات ومعالجات inline. شيلهم لما يبقى فيه build step.
    if not request.path.startswith(('/static/', '/api/')):
        response.headers['Content-Security-Policy'] = '; '.join([
            "default-src 'self'",
            # ⚠️ `'unsafe-eval'` **اتشالت**.
            #
            # التعليق فوق كان بيقول إنها مطلوبة لأن «Tailwind CDN
            # بيولّد ستايل وقت التشغيل» — بس Tailwind CDN اتشال
            # خلاص والـCSS بقى مبني مسبقاً (`tailwind.min.css`).
            # التبرير فضل مكتوب بعد ما السبب اختفى.
            #
            # اتأكدنا: **صفر** `eval()` و**صفر** `new Function()` في
            # القوالب و`static/js` و`static/game` وكل المكتبات
            # المورّدة. فالسماح كان بيوسّع سطح الهجوم من غير مقابل.
            #
            # المكسب حقيقي: مع `'unsafe-inline'` لسه موجودة (بسبب
            # ٤٣٧ معالج inline)، شيل `'unsafe-eval'` بيمنع المهاجم
            # من بناء كود من نص وقت التشغيل — وده أهم أداة في
            # حمولات XSS المتقدّمة.
            #
            # ⚠️ لو ضفت مكتبة بتستخدم eval، الصفحة هتقع. شغّل
            # `tools/check_csp.py` وجرّب الصفحات في المتصفح.
            #
            # `cdn.tailwindcss.com` اتشال (ذِكره الوحيد في تعليق)،
            # و`cdnjs.cloudflare.com` اتشال (صفر استخدام في المشروع).
            # الباقي مستخدم فعلاً: jsdelivr لـsupabase-js وأيقونات
            # Tabler، وunpkg لـThree.js في `world.html`.
            #
            # ══════════════════════════════════════════════════════
            #  ⚠️ `'unsafe-inline'` اتشالت من `script-src` — بس على
            #  الصفحات اللي اتنضّفت فعلاً.
            # ══════════════════════════════════════════════════════
            #
            #  دي الحماية الأساسية ضد XSS: من غيرها، أي نص بيتحقن في
            #  الصفحة يقدر ينفّذ كود. معاها، الحقن بيقف عند الحقن.
            #
            #  اتشالت بعد ما `admin.html` بقى **صفر** معالج inline
            #  و**صفر** بلوك `<script>` جوّاه:
            #    • ٣١٦ معالج في القالب → تفويض أحداث على `document`
            #    • ٢٠٦ معالج بيتولّدوا وقت التشغيل → إغلاقات (`__on`)
            #    • ٩ بلوكات `<script>` → ملفات في `static/js/inline/`
            #
            #  ⚠️ الصفحات التانية **لسه مش نضيفة**: `map.html` (١٤
            #  معالج + ٣٨ك سكربت)، `world.html` (٢٢)، `landing.html`
            #  (١٦)، `offer.html` (٣)، `skills.html` (٢). تشديد
            #  الـCSP عليها دلوقتي بيوقّفها.
            #
            #  فالقرار: نشدّ على اللي اتنضّف، ونسيب الباقي لحد ما
            #  يتنضّف. الفصل ده مش حل وسط — `/admin` هو الصفحة اللي
            #  فيها بيانات ١٠ آلاف عميل، والباقي عرض.
            #
            #  لما صفحة تتنضّف: ضيفها لـ`_CSP_STRICT_PATHS` وبس.
            #  ⚠️ `unpkg.com` **اتشال من الصفحات الصارمة**.
            #
            #  ذِكره الوحيد في المشروع كله هو الـimportmap بتاع
            #  Three.js في `world.html` — وهي صفحة **مش** صارمة.
            #  يعني على `/admin` كان مصدر مسموح من غير أي ملف
            #  بيتحمّل منه، وunpkg بيقدّم **أي** حزمة npm: فحقن
            #  `<script src="https://unpkg.com/...">` كان بيعدّي
            #  من الـCSP ويشتغل. ده بيلغي نص فايدة شيل
            #  `'unsafe-inline'`.
            #
            #  jsdelivr **لازم يفضل**: `admin.html` بيحمّل منه
            #  `supabase-js@2` (تسجيل الدخول نفسه) وخط أيقونات
            #  Tabler. شيله بيقفل الدخول على الكل.
            "script-src 'self' "
            + ("" if _csp_strict(request.path) else "'unsafe-inline' ")
            + "https://cdn.jsdelivr.net"
            + ("" if _csp_strict(request.path) else " https://unpkg.com"),
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
            "https://cdn.jsdelivr.net https://unpkg.com",
            # jsdelivr لازم يبقى هنا كمان مش في style-src بس: ملف
            # CSS بتاع Tabler بيجيب الـ.woff2 من نفس المصدر، وإغفاله
            # بيحوّل كل الأيقونات لمربعات فاضية.
            # شغّل tools/check_csp.py قبل أي تعديل على السطر ده.
            "font-src 'self' data: https://fonts.gstatic.com "
            "https://cdn.jsdelivr.net https://unpkg.com",
            "img-src 'self' data: blob: https:",
            # ⚠️ `blob:` مش رفاهية: GLTFLoader في Three.js بيجيب
            # التكستشرات بـfetch على blob URL. من غيره المتصفح بيرفض
            # الاتصال، والمباني في `/world` بتطلع **بغير خامات** —
            # والخطأ بيظهر في الكونسول بس، فمحدش ياخد باله.
            # (اتمسك بفحص المتصفح: "Refused to connect ... blob:")
            "connect-src 'self' blob: https://*.supabase.co wss://*.supabase.co "
            "https://ipapi.co https://hooks.zapier.com",
            "frame-ancestors 'self'",
            # ⚠️ من غير السطر ده مفيش `media-src`، فبيقع على
            # `default-src 'self'` — و`blob:` مش جوّاه. الرسايل
            # الصوتية في شات الفريق بتتجاب كاملة وتتشغّل من blob
            # (البث المباشر بيتقطع لأن ملف MediaRecorder مالوش مدة)،
            # فكانت بترفض بـMEDIA_ERR_SRC_NOT_SUPPORTED وسطر واحد
            # في الكونسول — الزرار بيتضغط وما بيحصلش حاجة.
            "media-src 'self' blob: data:",
            # عارض الملفات بيعرض الـPDF في iframe من نفس الدومين
            "frame-src 'self' blob:",
            "base-uri 'self'",
            "form-action 'self'",
            "object-src 'none'",
        ])

    # ─── كاش الملفات الثابتة ───
    #
    # ⚠️ كان `no-store` على **كل** `/static/`. يعني المتصفح ممنوع
    # يخزّن أي حاجة: ١.٥ ميجا جافاسكربت + ١٣٣ كيلوبايت CSS + الخطوط
    # كانوا بيتحمّلوا **من الأول في كل فتحة للصفحة**. قياس Lighthouse
    # على موبايل/شبكة بطيئة: أول رسمة بعد ١٠.٧ ثانية، وحجم الصفحة
    # ٣ ميجا. `no-store` كمان بيلغي الـETag، فحتى الرد الفاضي (304)
    # اللي بيوفّر النقل كان ممنوع.
    #
    # السبب المكتوب كان «عشان المتصفح ياخد آخر كود». الحل الصح لده
    # هو `?v=` — وهو **موجود فعلاً** على ٤٧ من ٦٠ ملف في القوالب.
    #
    # القاعدة دلوقتي على تلات درجات:
    if request.path.startswith('/static/'):
        # ١. `sw.js` و`manifest.json` — **ممنوع** يتخزّنوا مهما حصل.
        #    الـservice worker المخزّن بيقفل التحديثات على المستخدم
        #    للأبد، وده أخطر من أي مكسب في السرعة.
        if request.path in ('/static/sw.js', '/static/manifest.json'):
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
        # ٢. عليه `?v=` → المسار نفسه بيتغيّر مع أي تعديل، فالتخزين
        #    الطويل آمن. `immutable` معناها مايسألش عنه خالص.
        elif request.query_string:
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
            response.headers.pop('Pragma', None)
            response.headers.pop('Expires', None)
        # ٣. من غير `?v=` (١٣ ملف) → `max-age=0` مع ETag. المتصفح
        #    بيسأل كل مرة، والسيرفر بيرد 304 فاضي لو الملف ماتغيّرش.
        #    طلب بدل تحميل — مش أحسن حاجة، بس آمن مع ملف مالوش نسخة.
        else:
            response.headers['Cache-Control'] = 'public, max-age=0, must-revalidate'
            response.headers.pop('Pragma', None)
            response.headers.pop('Expires', None)
    # صفحات الإدارة/التطبيق (HTML) — ممنوع تتخزّن في كاش المتصفح أو أي
    # بروكسي (SEC-04). صفحة حسّاسة بتقود لبيانات ١٠ آلاف عميل.
    elif not request.path.startswith('/api/') and (
            request.path.rstrip('/') in ('/admin', '/agent')
            or request.path.startswith('/admin/')):
        response.headers['Cache-Control'] = 'no-store, private'
        response.headers['Pragma'] = 'no-cache'

    # API version negotiation hint — flagged so clients can migrate to /api/v1/.
    path = request.environ.get('PATH_INFO', '')
    if path.startswith('/api/'):
        response.headers['X-API-Version'] = CURRENT_API_VERSION
        if not request.environ.get('ALSAEB_API_VERSIONED'):
            response.headers['Deprecation'] = 'true'
            response.headers['Link'] = '</api/v1/>; rel="alternate"'
    return response


# ==================== PUBLIC ROUTES ====================

@app.route('/api/health')
def api_health():
    return jsonify({
        'message': 'Welcome to AlSaeb CRM API',
        'status': 'online',
        'version': '1.0.1 (Enterprise Build)',
        'admin_panel': '/admin',
    })


# ═══════════════════════════════════════════════════════════════════
#  ختم النسخة — عشان الصفحة المفتوحة تعرف إن فيه نشر جديد
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ المشكلة اللي المسار ده اتعمل لها:
#
#  الـservice worker بقى network-first على الـHTML، يعني أي **فتحة
#  جديدة** للصفحة بتجيب أحدث نسخة. بس فريق المبيعات مابيفتحش الصفحة
#  من أول وجديد — بيسيب التبويب مفتوح اليوم كله. فالنشر بيوصل السيرفر
#  والمندوب فاضل شغّال على الجافاسكربت القديم لحد ما يعمل ريفرش بإيده.
#
#  يعني أي إصلاح بننشره (زي إصلاح المكالمة) مايوصلش اللي محتاجه
#  دلوقتي. الصفحة لازم تعرف لوحدها إن فيه نسخة جديدة.
#
#  الرد خفيف عن قصد (سطر واحد) والمسار **من غير توثيق**: ده رقم
#  نسخة، مش بيانات. وبيتنده كل ٥ دقايق من التبويب الظاهر بس.
@app.route('/api/build')
def api_build():
    """ختم النسخة المنشورة حاليًا — الواجهة بتقارنه باللي محمّلة بيه.

    `force_at` بيتحط لما الأدمن يضغط «حدّث الكل» — أي تبويب مفتوح
    بنسخة أقدم من الوقت ده بيعيد التحميل فورًا من غير ما يستنى
    المستخدم يوافق. ده الفرق بين «فيه تحديث لو حابب» وبين إجبار
    الفريق كله على نسخة واحدة.
    """
    force_at = None
    with quiet():
        row = db.table('app_settings').select('value').eq(
            'key', 'force_client_refresh').limit(1).execute().data
        if row:
            force_at = (row[0].get('value') or {}).get('at')
    # نفس مصدر `asset()` بالظبط. لو استعملنا مصدر تاني، الرقمين
    # بيختلفوا وقت ما `GIT_SHA` تتحط أو تتشال، والصفحة تفضل تقول
    # «فيه تحديث» للأبد.
    return jsonify({
        'build': asset('/static/js/app/01-config-supabase.js').split('?v=')[-1],
        'force_at': force_at,
    })


# ═══════════════════════════════════════════════════════════════════
#  فحص عميق — بيلمس طبقة البيانات فعلاً
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ `/api/health` فوق بيرجّع 200 **طول ما فلاسك واقف** — حتى لو
#  PostgREST واقع وكل شاشة في النظام بترمي خطأ. يعني الـhealthcheck
#  بتاع دوكر كان بيقول «سليم» والنظام مش شغّال عند المستخدم.
#
#  المسار ده بيعمل أرخص استعلام حقيقي ممكن (صف واحد) وبيرجّع 503 لو
#  وقع — فالحارس اللي بره يقدر يفرّق بين «فلاسك واقف» و«النظام شغّال».
# ⚠️ الجداول اللي لو واحد فيهم مش راد، النظام مكسور عند المستخدم.
#
# القايمة دي **مش** كل الجداول — دي اللي بتغطي المسارات الأساسية:
# الدخول والصلاحيات · الليدز · تسجيل الأفعال · تحويل العملاء
# للموظفين · قياس الوكيل.
_HEALTH_TABLES = ('employees', 'leads', 'actions_log', 'lead_handoffs', 'agent_runs')


@app.route('/api/health/deep')
def api_health_deep():
    """200 = طبقة البيانات ردّت فعلاً. 503 = فيه حاجة مكسورة.

    ⚠️ **بيفحص أكتر من جدول عن قصد.**

    كان بيفحص `employees` بس. والمشكلة إن PostgREST بيحتفظ بنسخة
    من السكيما في الذاكرة، فجدول جديد بيرجّع **404** لحد ما حد
    يقوله يحدّث — والجداول القديمة بتفضل شغّالة عادي.

    يعني الفحص كان بيقول «سليم» والنظام نصّه مكسور.

    حصل فعلاً (١٠ سبتمبر ٢٠٢٦): `agent_runs` كان بيرجّع 404 ليوم
    كامل. جدول قياس الوكيل فضل فاضي، والقراءة اتفسّرت «محدش
    بيستخدم الوكيل» — والحقيقة إن التسجيل هو اللي كان مكسور.

    الفحص ده بيمسك الانحراف ده في أول ٥ دقايق بدل يوم، لأن المراقب
    الخارجي بيدق عليه.
    """
    broken = []
    for t in _HEALTH_TABLES:
        try:
            db.table(t).select('*', count='exact').limit(1).execute()
        except Exception as e:
            # بيتسجّل لكل جدول لوحده: اسم الجدول اللي وقع هو
            # المعلومة اللي بتوفّر ساعة تشخيص الساعة ٣ الفجر.
            logger.warning('فحص عميق: الجدول %s مش راد — %s', t, str(e)[:120])
            broken.append({'table': t, 'error': str(e)[:120]})

    if not broken:
        return jsonify({'status': 'ok', 'db': 'up',
                        'tables_checked': len(_HEALTH_TABLES)})

    logger.error('فحص عميق: %d جدول مش راد — %s',
                 len(broken), ', '.join(b['table'] for b in broken))
    return jsonify({
        'status': 'error', 'db': 'down',
        'broken_tables': broken,
        'hint': 'لو الجدول موجود في Postgres، السكيما بتاعة PostgREST قديمة: '
                "NOTIFY pgrst, 'reload schema'  أو  docker restart alsaeb-postgrest",
    }), 503


# ==================== API DOCS (OpenAPI / Swagger) ====================
# Auto-generated from Flask's url_map + view docstrings — no extra runtime dep.
# Needed for the mobile app's client codegen. Spec is public (no secrets);
# every route still enforces its own auth decorators.

_PATH_PARAM_RE = re.compile(r'<(?:[^:<>]+:)?([^:<>]+)>')


def _build_openapi_spec():
    """Introspect the running app and emit an OpenAPI 3.0 document."""
    paths = {}
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        route = rule.rule
        if not route.startswith('/api/'):
            continue  # document the JSON API surface only

        # /api/leads/<lead_id> → /api/leads/{lead_id}
        oapi_path = _PATH_PARAM_RE.sub(r'{\1}', route)
        params = [
            {
                'name': m,
                'in': 'path',
                'required': True,
                'schema': {'type': 'string'},
            }
            for m in _PATH_PARAM_RE.findall(route)
        ]

        view = app.view_functions.get(rule.endpoint)
        doc = (view.__doc__ or '').strip() if view else ''
        summary = doc.splitlines()[0].strip() if doc else rule.endpoint
        # tag = first meaningful path segment after /api/
        segs = [s for s in oapi_path.split('/') if s and not s.startswith('{')]
        tag = segs[1] if len(segs) > 1 else 'api'

        methods = sorted(rule.methods - {'HEAD', 'OPTIONS'})
        entry = paths.setdefault(oapi_path, {})
        for method in methods:
            op = {
                'tags': [tag],
                'summary': summary,
                'operationId': f'{method.lower()}_{rule.endpoint}',
                'responses': {
                    '200': {'description': 'Success'},
                    '400': {'description': 'Bad request'},
                    '401': {'description': 'Unauthorized'},
                },
            }
            if params:
                op['parameters'] = params
            if method in ('POST', 'PUT', 'PATCH'):
                op['requestBody'] = {
                    'required': False,
                    'content': {'application/json': {'schema': {'type': 'object'}}},
                }
            entry[method.lower()] = op

    return {
        'openapi': '3.0.3',
        'info': {
            'title': 'AlSaeb CRM API',
            'description': 'Gamified real-estate sales CRM. '
                           'Auth: send `Authorization: Bearer <supabase-jwt>`. '
                           'Prefer the versioned prefix `/api/v1/`.',
            'version': CURRENT_API_VERSION + '.0',
        },
        'servers': [
            {'url': '/api/v1', 'description': 'Versioned (recommended)'},
            {'url': '/api', 'description': 'Unversioned (deprecated)'},
        ],
        'components': {
            'securitySchemes': {
                'bearerAuth': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'},
            },
        },
        'security': [{'bearerAuth': []}],
        'tags': sorted({op['tags'][0]
                        for methods in paths.values()
                        for op in methods.values()}),
        'paths': {
            # strip the /api prefix so it sits under the chosen server base
            p[len('/api'):] or '/': v for p, v in paths.items()
        },
    }


def _api_docs_enabled() -> bool:
    """هل توثيق الـAPI مسموح؟

    الافتراضي **مقفول**. ده كان مكشوف على الإنترنت وبيرجّع 200 من غير
    توكن — يعني أي حد (ومنافس) يقدر يقرا خريطة كل الـendpoints
    والمعاملات بتاعتها. ده مش تسريب بيانات لكنه بيوفّر على المهاجم
    مرحلة الاستطلاع بالكامل.

    للتشغيل محلياً: API_DOCS_ENABLED=1 في .env
    """
    return os.getenv('API_DOCS_ENABLED', '0').lower() in ('1', 'true', 'yes')


@app.route('/api/openapi.json')
def openapi_spec():
    """OpenAPI 3.0 spec describing every JSON endpoint (auto-generated).

    ⚠️ **مافيش `@check_role` هنا عن قصد**: الديكوريتر ده معرّف **بعد**
    الراوت ده في الملف، فاستخدامه هنا بيرمي NameError وقت الاستيراد
    ويمنع التطبيق من الإقلاع أصلاً. الحارس هو فحص وقت التشغيل تحت.
    """
    if not _api_docs_enabled():
        return error_response('غير موجود', 404)
    return jsonify(_build_openapi_spec())


@app.route('/api/docs')
def api_docs():
    """Interactive Swagger UI for the API (served from CDN).

    بنرجّع 404 مش 403 لما يكون مقفول — 403 بتأكّد للمهاجم إن الصفحة
    موجودة وتستاهل محاولة.
    """
    if not _api_docs_enabled():
        return error_response('غير موجود', 404)
    return Response('''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>AlSaeb CRM API — Docs</title>
<link rel="icon" type="image/png" href="/static/logo.png"/>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css"/>
<style>body{margin:0;background:#0a0a0a}.topbar{display:none}</style>
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js"></script>
<script>
window.onload = function () {
  window.ui = SwaggerUIBundle({
    url: '/api/openapi.json',
    dom_id: '#swagger-ui',
    deepLinking: true,
    presets: [SwaggerUIBundle.presets.apis],
  });
};
</script>
</body>
</html>''', mimetype='text/html')


# صفحة الهبوط التسويقية — **مطفية افتراضياً**.
#
# الملف `templates/landing.html` موجود زي ما هو، بس مش منشور. ليه
# إعداد مش حذف: الصفحة فيها شغل، ولسه فيها حاجات ناقصة (رقم واتساب
# وهمي، ونموذج مابيحفظش الليد). نشرها وهي كده أسوأ من إخفاؤها —
# زائر بيسيب بياناته في نموذج مش شغّال بيعتبر إنه كلّمنا وإحنا
# مارديناش.
#
# تشغيلها لما تكون جاهزة: `LANDING_ENABLED=1` في .env.
LANDING_ENABLED = os.getenv('LANDING_ENABLED', '0') == '1'


@app.route('/')
@app.route('/landing')
@app.route('/pricing')
def marketing_landing():
    """
    الصفحة الرئيسية.

    مطفية = `/` بيوديك على `/admin` على طول، و`/landing` و`/pricing`
    بيرجّعوا 404. مفيش أي صفحة تسويقية منشورة.

    ⚠️ كان فيه **صفحتين هبوط**: واحدة مكتوبة HTML جوّه الملف ده على
    `/` (بوابة روابط بالألوان الدهبية القديمة)، وواحدة تسويقية كاملة
    في `templates/landing.html`. القديمة اتشالت خالص.
    """
    if not LANDING_ENABLED:
        # ⚠️ **الجذر كمان بيرجّع 404** — مطلوب إن الدومين يبان كأن
        # مفيهوش حاجة. `LANDING_ROOT_REDIRECT=1` بيرجّعه يحوّل على
        # `/admin` لو غيّرت رأيك.
        #
        # النتيجة اللي لازم تعرفها: اللي بيكتب الدومين لوحده
        # هيلاقي 404 — لازم يكتب `/admin`. برنامج الديسكتوب مش
        # متأثر (بيفتح المسارات مباشرةً).
        if request.path == '/' and os.getenv('LANDING_ROOT_REDIRECT', '0') == '1':
            return redirect('/admin')
        return error_response('غير موجود', 404)
    return render_template('landing.html')


_LANDING_TEAM_SIZES = ('1-4', '5-10', '11-25', '25+')
_UAE_MOBILE_RE = re.compile(r'^(?:\+?971|0)?5\d{8}$')


@app.route('/api/public/landing-lead', methods=['POST'])
def landing_lead():
    """
    نموذج «احجز ديمو» في صفحة الهبوط.

    ⚠️ الصفحة مابتعرفش مفتاح الويب هوك — أي حد بيقرا الجافاسكربت.
    المسار ده بيجيب الحملة من `LANDING_CAMPAIGN_ID` في السيرفر،
    وبيسجّل الليد بنفس منطق `generic_webhook_lead`.
    """
    if not LANDING_ENABLED:
        return error_response('غير موجود', 404)
    if not _ip_rate_ok('landing_lead', max_per_min=5):
        return error_response('طلبات كتير — جرّب بعد دقيقة', 429)

    body = request.get_json(silent=True) or {}
    # honeypot: بوت ملا الخانة المخفية. نرجّع نجاح عشان مايعرفش.
    if (body.get('website') or '').strip():
        return success_response({}, 'ok')

    name = (body.get('name') or '').strip()[:120]
    company = (body.get('company') or '').strip()[:160]
    team = (body.get('team_size') or '').strip()
    phone = re.sub(r'[\s\-()]', '', body.get('phone') or '')
    if not (name and company and phone and team):
        return error_response('كل الخانات مطلوبة', 400)
    if team not in _LANDING_TEAM_SIZES:
        return error_response('عدد المندوبين غير صحيح', 400)
    if not _UAE_MOBILE_RE.match(phone):
        return error_response('رقم الواتساب غير صحيح', 400)

    campaign_id = os.getenv('LANDING_CAMPAIGN_ID', '').strip()
    if not campaign_id:
        logger.error('LANDING_CAMPAIGN_ID مش متظبط — ليد من صفحة الهبوط اترفض: %s', phone)
        return error_response('الخدمة غير متاحة مؤقتاً', 503)
    try:
        camp = db.table('ad_campaigns').select('*').eq('id', campaign_id).limit(1).execute()
        if not camp.data:
            logger.error('LANDING_CAMPAIGN_ID=%s مش موجود في ad_campaigns', campaign_id)
            return error_response('الخدمة غير متاحة مؤقتاً', 503)
        _ingest_campaign_leads(camp.data[0], [{
            'phone': phone,
            'name': name,
            'source': 'landing',
            'notes': f'المكتب: {company} · عدد المندوبين: {team}',
            'utm_source': (body.get('utm_source') or '')[:100] or None,
            'utm_medium': (body.get('utm_medium') or '')[:100] or None,
            'utm_campaign': (body.get('utm_campaign') or '')[:100] or None,
        }])
    except Exception:
        logger.exception('تسجيل ليد صفحة الهبوط فشل: %s', phone)
        return error_response('حصل خطأ، جرّب تاني أو كلّمنا على واتساب', 500)
    return success_response({}, 'ok')


@app.route('/admin')
def admin_panel():
    """Serve the single-page admin panel."""
    return render_template('admin.html')


@app.route('/agent')
def agent_app():
    """[مؤرشف] صفحة الموظف اتشالت — النظام اتوحّد؛ تحويل للوحة الموحّدة."""
    return Response(status=302, headers={'Location': '/admin'})


@app.route('/map')
def journey_map():
    """Gamified RPG journey map — fog-of-war progression path."""
    return render_template('map.html')


@app.route('/game3d')
@app.route('/game')
def office_game_3d():
    """AlSaeb 3D Game — Three.js immersive CRM experience."""
    return render_template('world.html')


@app.route('/world')
def open_world():
    """AL SAEB World — new open-world city engine (Phase 0 foundation)."""
    return render_template('world.html')


@app.route('/skills')
def skills_tree():
    """Skills tree — progression nodes unlocked by the player's counters."""
    return render_template('skills.html')


@app.route('/favicon.ico')
def favicon():
    # Use brand logo as favicon (browsers accept PNG via .ico route)
    import os as _os
    if _os.path.exists(_os.path.join(app.static_folder, 'favicon.ico')):
        return send_from_directory('static', 'favicon.ico', mimetype='image/x-icon')
    return send_from_directory('static', 'logo.png', mimetype='image/png')


@app.route('/privacy')
@app.route('/privacy.html')
def privacy_policy():
    """سياسة الخصوصية — مطلوبة لنشر تطبيق الموبايل على Google Play."""
    try:
        return render_template('privacy.html')
    except Exception:
        return "Privacy policy not found", 404


@app.route('/api/trial')
def trial_status():
    """حالة فترة التجربة — الواجهة بتقرا منها العدّاد وشاشة الانتهاء."""
    return jsonify(trial_gate.status())


@app.route('/api/config')
def public_config():
    """
    Public config لاستخدام الـ client-side Supabase SDK.
    الـ anon key آمن للـ browser (بيحترم RLS policies).
    """
    return jsonify({
        'supabase_url':      os.getenv('SUPABASE_URL'),
        'supabase_anon_key': os.getenv('SUPABASE_ANON_KEY'),
        'vapid_public_key':  os.getenv('VAPID_PUBLIC_KEY', ''),
    })


# ⚠️ كان كل تقرير CSP بيفتح `threading.Thread` **جديد** لوحده لتسجيله.
# المتصفح بيبعت تقرير واحد لكل عنصر مخالف في الصفحة — يعني فتحة صفحة
# فيها عشرات المخالفات بتبعت عشرات الطلبات في نفس الثانية (اتقاس:
# ٣٠+ طلب من ٤ متصفحات بس). كل طلب بيفتح Thread بيستنى القاعدة، فطابور
# منها بيضغط على خيوط gunicorn المحدودة ويسبب 502 عشوائية على طلبات
# تانية معاه في نفس اللحظة. طابور واحد بحجم محدود وThread استهلاك
# واحد بيبطّئ التسجيل شوية بس مايفتحش عدد خيوط بلا سقف.
_csp_report_queue = queue.Queue(maxsize=500)

def _csp_report_worker():
    while True:
        item = _csp_report_queue.get()
        try:
            db.rpc('record_csp_violation', item).execute()
        except Exception:
            logger.debug('csp violation record failed', exc_info=True)
        finally:
            _csp_report_queue.task_done()

threading.Thread(target=_csp_report_worker, daemon=True).start()


@app.route('/api/csp-report', methods=['POST'])
def csp_report():
    """
    مستقبِل تقارير CSP في وضع المراقبة (nginx-csp-report-only.conf).

    مفتوح من غير توثيق **بقصد**: المتصفح بيبعت التقرير من غير أي
    هيدرز مننا. عشان كده الرد ٢٠٤ دايمًا ومفيش أي كتابة في القاعدة —
    اللوج بس، فأسوأ حالة إن حد يزنّق الملف مش الجدول.
    """
    try:
        body = request.get_json(force=True, silent=True) or {}
        r = body.get('csp-report', body)
        directive = (r.get('violated-directive') or r.get('effective-directive') or '')[:120]
        blocked = (r.get('blocked-uri') or '')[:300]
        document = (r.get('document-uri') or '')[:300]
        logger.warning(
            'CSP-VIOLATION directive=%s blocked=%s doc=%s line=%s sample=%.120s',
            directive, blocked, document, r.get('line-number'),
            (r.get('script-sample') or ''),
        )

        # ⚠️ اللوج لوحده مابيكفيش: `docker compose up --build` بيعمل
        # كونتينر جديد فالـstdout بيروح معاه. نشرنا ١٢ مرة في يوم واحد
        # والتقارير اتمسحت كلها — يعني «نجمّع أسبوع ونقرر» مكانتش
        # هتشتغل. الجدول بيعيش في pgdata.
        #
        # التخزين **مجمّع** مش سطر لكل تقرير: الراوت عام بالضرورة
        # (المتصفح مابيبعتش هيدرز مننا)، فسطر لكل طلب معناه إن أي حد
        # يملا القاعدة بحلقة curl. المفتاح الفريد بيحوّل الإدراج
        # لتحديث عدّاد — الحجم محدود بعدد المخالفات المختلفة.
        if directive:
            try:
                _csp_report_queue.put_nowait({
                    'p_directive': directive,
                    'p_blocked': blocked,
                    'p_document': document,
                    'p_sample': (r.get('script-sample') or '')[:200] or None,
                    'p_line': r.get('line-number') if isinstance(
                        r.get('line-number'), int) else None,
                })
            except queue.Full:
                # طابور ممتلئ = دفعة مخالفات كبيرة جدًا دلوقتي. نسيب التسجيل
                # ونرد بسرعة — الرد للمتصفح أهم من عدّ مخالفة زيادة.
                logger.debug('csp report queue full — dropping one report')
    except Exception:
        # الكتم هنا مقصود — التقرير جاي من المتصفح وممكن يبقى بأي شكل،
        # ومش هنرجّع خطأ عليه. بس الكتم من غير تسجيل بيخفي لو الشكل
        # اتغيّر وإحنا فاكرين إن مفيش مخالفات (`test_no_bare_pass_handler`).
        logger.debug('تقرير CSP بشكل غير متوقّع', exc_info=True)
    return '', 204

# ملحوظة أمان: /api/debug/stats اتشال — كان مسار عام بيكشف إحصائيات
# المسار كله بدون تسجيل دخول (وكان مكتوب في وصفه "Remove in production").
# لو محتاج نفس البيانات استخدم /api/kpi أو لوحة التحكم.


# النواة المشتركة اتنقلت لـ core.py (راجع الملف للتفاصيل)
import contact_privacy  # noqa: E402
from core import (  # noqa: E402
    db, supabase, supabase_auth,
    success_response, error_response,
    require_auth, check_role, audit_log, rate_limit, cached_response,
    paginated, paginated_response, PAGE_SIZE_MAX,  # noqa: F401
    _invalidate_lock_cache, invalidate_role_cache,
    lang_of, invalidate_lang_cache,  # noqa: F401
    # بنية تحتية مشتركة اتنقلت للنواة كمان
    send_email, fire_webhooks, send_push_to_employee, _ip_rate_ok, _client_ip,  # noqa: F401
    _PERSONAL_DOC_CATS,
    _my_role, has_permission, require_permission,  # noqa: F401
    # الحسابات لصاحب النظام وحده — طلب حسين بعد واقعة ترقية ريم بالغلط
    require_accounts_owner, is_accounts_owner, ACCOUNTS_OWNER_MSG,  # noqa: F401
    can_manage_accounts, ACCOUNTS_DENIED_MSG,  # noqa: F401
    require_data_owner,  # noqa: F401
    VALID_ROLES, ROLE_GRANTS, SELLING_ROLES,  # noqa: F401
    XP_CONFIG, get_power_hour_multiplier, get_skill_xp_multiplier,
    quiet,
    # وضع الوكيل + الإعدادات العامة — الفحص لازم يبقى عند كل نقطة
    # بتحرّك ليد تلقائيًا، مش عند الاقتراح.
    agent_is_observing, agent_paused_response, agent_mode, get_setting, set_setting,  # noqa: F401
    # صلاحية التسويق — استثناء بالشخص مش بالدور (شوف core.py)
    require_marketing, can_see_marketing, marketing_allowed_ids,  # noqa: F401
    # بناء فلاتر PostgREST بأمان — إجباري مع `.or_()` لأنها بتاخد
    # تعبير الفلتر كنص كامل، فأي نص مستخدم خام فيها = حقن شروط.
    pgrst_lit, or_ilike,
    # الأسماء اللي تحت مستوردة عن قصد وإن كانت مش مستخدمة في app.py نفسه:
    # الاختبارات بتوصلها عن طريق app.<name> (الكاشات بتتنضّف بين الاختبارات،
    # و RATE_LIMIT_BACKEND و _rate_limit_db بيتفحصوا في test_phase2_infra,
    RATE_LIMIT_BACKEND, _rate_limit_db, _verify_token_cached, _is_user_locked,  # noqa: F401
    _token_cache, _token_cache_lock, _locked_cache, _resp_cache, _rate_cache,  # noqa: F401
)

# ─── الوحدات المفصولة (Blueprints) ───
# كل وحدة بمجالها في modules/. المسارات زي ما هي — الفصل تنظيمي بس.
from modules.accounting import bp as accounting_bp  # noqa: E402
from modules.messaging import bp as messaging_bp  # noqa: E402
from modules.gamification import bp as gamification_bp  # noqa: E402
from modules.offers import bp as offers_bp  # noqa: E402
from modules.agent_chat import bp as agent_chat_bp  # noqa: E402
from modules.system_health import bp as system_health_bp  # noqa: E402
from modules.bot_admin import bp as bot_admin_bp  # noqa: E402

for _bp in (accounting_bp, offers_bp, messaging_bp, gamification_bp,
            agent_chat_bp, system_health_bp, bot_admin_bp):
    app.register_blueprint(_bp)


@app.errorhandler(Exception)
def handle_global_exception(e):
    """Global exception handler to capture all unhandled 500 errors.
    Logs to Python logger and persists in Supabase system_error_logs table."""
    import traceback
    from werkzeug.exceptions import HTTPException

    status_code = e.code if isinstance(e, HTTPException) else 500

    # أخطاء 4xx (زي 404/405) أغلبها بوتات أو طلبات غلط — نرجّعها من غير ضجيج
    # ومن غير ما نسجّلها في system_error_logs عشان مايتلوّثش جدول الأخطاء الحقيقية.
    if isinstance(e, HTTPException) and status_code < 500:
        return error_response(str(e), status_code)

    logger.exception("Unhandled exception occurred: %s", e)

    # ══════════════════════════════════════════════════════════════
    #  إنذار برّه النظام — عطل حقيقي، مش ضجيج
    # ══════════════════════════════════════════════════════════════
    #
    #  ⚠️ الوصول لهنا معناه إن **طلب فشل بالكامل** والمستخدم شاف
    #  خطأ. ده بالظبط النوع اللي المفروض يوصلك على طول بدل ما تكتشفه
    #  لما حد يشتكي.
    #
    #  **ومش هيبعت عمّال على بطّال:** المفتاح هو
    #  `نوع الاستثناء + المسار` **من غير أي أرقام أو معرّفات**. يعني
    #  نفس العطل على ١٠٠ ليد مختلف = رسالة واحدة، مش مية. والكتم
    #  ٣٠ دقيقة لكل مفتاح لوحده، فعطل تاني مختلف بيوصل فورًا.
    #
    #  4xx مابيوصلش خالص — اتصفّى فوق. دي طلبات غلط أو بوتات، مش
    #  أعطال.
    with quiet('إنذار خطأ السيرفر'):
        import alerting
        _sig = '%s@%s' % (type(e).__name__, request.path)
        alerting.send(
            'عطل في السيرفر — %s' % type(e).__name__,
            f'المسار: {request.method} {request.path}  |  الخطأ: {str(e)[:300]}',
            key='http500:' + _sig)

    # Extract details
    error_msg = str(e)
    error_stack = traceback.format_exc()
    endpoint = request.path
    method = request.method
    user_id = getattr(request, 'user_id', None)
    ip_address = _client_ip()   # مش الهيدر الخام — العميل بيكتبه
    user_agent = request.headers.get('User-Agent', '')[:500]

    # Save to database in a non-blocking thread
    def _save_log():
        try:
            db.table('system_error_logs').insert({
                'error_message': error_msg,
                'error_stack': error_stack,
                'endpoint': endpoint,
                'method': method,
                'user_id': user_id,
                'ip_address': ip_address,
                'user_agent': user_agent
            }).execute()
        except Exception as db_err:
            logger.warning('Failed to save error log to Supabase: %s', db_err)

    threading.Thread(target=_save_log, daemon=True).start()

    return error_response("Internal server error occurred.", status_code)


def _render_template_vars(text, lead):
    """استبدال متغيرات القوالب ({{name}}, {{project}}, {{phone}}, {{agent}}).

    بيجيب اسم المشروع من جدول projects عبر lead.project_id (لو موجود
    و{{project}} مستخدم في القالب فقط، عشان نتجنب query زيادة).
    """
    if not text:
        return text

    name = (lead.get('name') or '').strip() or 'عميلنا الكريم'
    text = text.replace('{{name}}', name)
    text = text.replace('{{phone}}', lead.get('phone') or lead.get('phone_clean') or '')

    if '{{project}}' in text:
        project_name = ''
        project_id = lead.get('project_id')
        if project_id:
            with quiet():
                proj = db.table('projects').select('name').eq(
                    'id', project_id
                ).single().execute()
                if proj.data:
                    project_name = proj.data.get('name') or ''
        text = text.replace('{{project}}', project_name or 'مشروعنا')

    if '{{agent}}' in text:
        agent_name = ''
        with quiet():
            user = getattr(request, 'user', None)
            if isinstance(user, dict):
                agent_name = user.get('name') or user.get('full_name') or ''
        text = text.replace('{{agent}}', agent_name or 'فريق المبيعات')

    return text


# ==================== LEADS ENDPOINTS ====================

@app.route('/api/leads', methods=['GET'])
@rate_limit('leads_list', max_per_min=90)
@require_auth
@paginated()
def get_leads():
    """جيب الليدز — الموظف يشوف بتوعه، الأدمن والمانيجر يشوفوا الكل"""
    try:
        status = request.args.get('status')
        quality = request.args.get('quality')
        project_id = request.args.get('project_id')
        search = request.args.get('search')
        assigned_to = request.args.get('assigned_to')  # للأدمن: فلتر بموظف معين
        ad_campaign_id = request.args.get('ad_campaign_id')  # فلتر بإعلان معين
        source = request.args.get('source')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        # `@paginated()` بيقرا `page` و(`per_page` أو `limit`) ويحطهم
        # على الطلب. القراءة اليدوية اللي كانت هنا اتشالت عشان الحل
        # يبقى واحد في كل المسارات — والسقف (٢٠٠) بيتفرض من مكان واحد.
        #
        # ⚠️ شكل الرد هنا **مش** `paginated_response`: الواجهة بتقرا
        # `data.leads` و`data.total`، وتغييرها لـ`items` بيكسر جدول
        # الليدز. التوحيد هنا في **قراءة** المعاملات مش في الرد.
        page, per_page = request.page, request.per_page

        # تحقق من الدور — الأدمن والمانيجر يشوفوا كل الليدز
        emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = emp.data and emp.data.get('role') in ('admin', 'manager', 'owner')

        # ⚠️ كان `*` — ٥٧ عمود لكل ليد × ٢٠ صف = ٢٨ كيلوبايت للصفحة.
        #
        # ٢٣ عمود منهم **مالهمش أي ذِكر** في `templates/`، `static/js/`،
        # ولا تطبيق الموبايل (`apps/mobile/`): `utm` الداخلية،
        # `lock_expires`/`locked_at`/`locked_by` (آلية القفل شغّالة على
        # السيرفر)، `phone_clean` (البحث بيستخدمه في الاستعلام مش في
        # الرد)، `hot_score`، `snooze_until`، `followup_*`... إلخ.
        #
        # كانوا بيتنقلوا على الشبكة ويتحلّلوا في المتصفح من غير ما حد
        # يقراهم. القايمة تحت مشتقّة من بحث فعلي عن كل اسم عمود في كل
        # الملفات اللي بتستهلك المسار ده — مش من تخمين.
        #
        # ⚠️ لو ضفت عمود جديد والواجهة محتاجاه، لازم يتضاف هنا كمان،
        # وإلا هيوصل `undefined` من غير أي خطأ.
        query = db.table('leads').select(
            'id, name, phone, email, status, quality, source, source_detail, '
            'assigned_to, assigned_at, released_at, project_id, offplan_project_id, '
            'ad_campaign_id, facebook_form_id, budget, bedrooms, property_type, '
            'developer, preferred_location, nationality, language, notes, '
            # ⚠️ `pinned_note` **مش عمود** في الجدول — بيتحط على كل صف
            # بعد الاستعلام من `lead_notes` (شوف الحلقة تحت). حطّه هنا
            # بيرمي 42703 ويوقّع المسار كله.
            # ⚠️ `created_by` لازم يبقى هنا: الواجهة بتعرض «أضافه: فلان»
            # في صفحة الليد، ومن غيره بيوصلها `undefined` من غير أي خطأ.
            'ai_summary, lead_score, contact_count, is_active, created_by, '
            # ⚠️ `followup_deadline` لازم يبقى هنا: الجدول والكروت
            # بيعرضوا «فاضل كام» على كل ليد عشان الموظف يشوف اللي
            # قرب يتسحب منه من غير ما يفتحه. من غير العمود ده الشارة
            # بتختفي في صمت (بيوصلها `undefined` من غير أي خطأ) —
            # وده بالظبط اللي كان حاصل قبل ما الميزة تتوصّل بالواجهة.
            'followup_deadline, '
            'created_at, updated_at, utm_source, utm_medium, utm_campaign, '
            'projects(name, slug)', count='exact'
        ).eq('is_active', True)

        if not is_admin:
            query = query.eq('assigned_to', request.user_id)
        elif assigned_to:
            query = query.eq('assigned_to', assigned_to)

        if status:
            query = query.eq('status', status)
        # ── التبويبات: نشط / صفقة / مخزن ──
        group = request.args.get('group')
        if group == 'active':
            query = query.not_.in_('status', ['closed_won', 'closed_lost', 'rejected'])
        elif group == 'deal':
            query = query.eq('status', 'closed_won')
        elif group == 'pool' and is_admin:
            query = query.is_('assigned_to', 'null')

        # ── الأدمن يشوف المسحوب بس ──
        #
        # الليدز اللي لسه في الأرشيف (٨,٩٣٣ من ٩,٦٣٣) كانت بتغرق القايمة
        # وتخلّي شغل الفريق الفعلي مش باين. هي **مش بتتشال** — مكانها
        # تبويب «المخزن» وصفحة أرشيف الليدز، والعدد ظاهر هناك.
        #
        # ⚠️ البحث مستثنى بالكامل. العميل اللي بيتصل ورقمه في الأرشيف
        # لازم يتلاقى، لأن `leads.phone_clean` **مالهوش قيد UNIQUE**
        # و`create_lead` مافيهوش فحص تكرار — فبحث بيقول «مفيش» معناه
        # إن اللي بيدوّر هيضيف الرقم تاني ويبقى في نسختين لنفس العميل،
        # كل واحدة عند مندوب.
        #
        # والموظف مالوش دعوة بالفرع ده أصلاً — هو شايف بتوعه بس من فوق.
        #
        # ⚠️ `if` مستقل مش `elif`: لو اتحط في السلسلة اللي فوق، تبويبات
        # «نشط» و«صفقات» هتفضل بتعرض غير المسحوب — والتبويبين دول
        # أكتر حاجة بتتفتح.
        if (is_admin and group != 'pool'
                and not (search or request.args.get('phone') or request.args.get('name'))):
            query = query.not_.is_('assigned_to', 'null')
        if quality:
            query = query.eq('quality', quality)
        if project_id:
            query = query.eq('project_id', project_id)
        if ad_campaign_id:
            query = query.eq('ad_campaign_id', ad_campaign_id)
        if source:
            query = query.eq('source', source)
        # ── الفلاتر الإضافية ──
        nationality = request.args.get('nationality')
        if nationality:
            query = query.eq('nationality', nationality)
        property_type = request.args.get('property_type')
        if property_type:
            query = query.eq('property_type', property_type)
        community = request.args.get('community')
        if community:
            query = query.ilike('preferred_location', f'%{community}%')
        rooms = request.args.get('rooms')
        if rooms:
            query = query.eq('bedrooms', rooms)
        phone_f = request.args.get('phone')
        if phone_f:
            query = query.ilike('phone_clean', f"%{re.sub(chr(92)+'D', '', phone_f)}%")
        name_f = request.args.get('name')
        if name_f:
            query = query.ilike('name', f'%{name_f}%')
        meta_form = request.args.get('meta_form')
        if meta_form:
            query = query.eq('facebook_form_id', meta_form)
        budget_min = request.args.get('budget_min')
        if budget_min:
            with contextlib.suppress(TypeError, ValueError):
                query = query.gte('budget', float(budget_min))
        budget_max = request.args.get('budget_max')
        if budget_max:
            with contextlib.suppress(TypeError, ValueError):
                query = query.lte('budget', float(budget_max))
        developer = request.args.get('developer')
        if developer:
            query = query.eq('developer', developer)
        offplan_project_id = request.args.get('offplan_project_id')
        if offplan_project_id:
            query = query.eq('offplan_project_id', offplan_project_id)
        if date_from:
            query = query.gte('created_at', date_from)
        if date_to:
            query = query.lte('created_at', date_to + 'T23:59:59')
        if search:
            # بحث في الاسم + التليفون + الإيميل + الملخص + المشروع + الحملة + الموظف
            or_parts = [or_ilike(
                ('name', 'phone', 'email', 'ai_summary'), search)]
            # بحث بالمطوّر (developer) واسم الحملة (campaign)
            try:
                proj_res = db.table('projects').select('id').ilike('name', f'%{search}%').execute()
                proj_ids = [p['id'] for p in (proj_res.data or [])]
                if proj_ids:
                    # الـids جاية من القاعدة (UUID) مش من المستخدم، بس
                    # بنغلّفها برضه: القاعدة إن **مفيش** قيمة تتشابك خام
                    # في تعبير `or=`. الاستثناءات هي اللي بتنسى.
                    or_parts.append(
                        f"project_id.in.({','.join(map(pgrst_lit, proj_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:755', exc_info=True)
            try:
                camp_res = db.table('ad_campaigns').select('id').ilike('name', f'%{search}%').execute()
                camp_ids = [c['id'] for c in (camp_res.data or [])]
                if camp_ids:
                    or_parts.append(
                        f"ad_campaign_id.in.({','.join(map(pgrst_lit, camp_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:762', exc_info=True)
            try:
                emp_res = db.table('employees').select('id').ilike('full_name', f'%{search}%').execute()
                emp_ids = [e['id'] for e in (emp_res.data or [])]
                if emp_ids:
                    or_parts.append(
                        f"assigned_to.in.({','.join(map(pgrst_lit, emp_ids))})")
            except Exception:
                logger.debug('عطل مكتوم في app.py:769', exc_info=True)
            query = query.or_(",".join(or_parts))

        # ── الترتيب: الجديد فوق ──
        #
        # للأدمن: الأحدث إنشاءً.
        #
        # للموظف: الأحدث **وصولاً ليه**. الفرق بيبان لما الأدمن يحوّل
        # له ليد قديم — بترتيب `created_at` لوحده بيروح مدفون في آخر
        # الصفحات والموظف مايعرفش إنه استلمه أصلاً.
        #
        # ⚠️ **مافيش `nullslast` هنا، وده مقصود.** `postgrest-py` بتاعت
        # النسخة دي بتعرف تخرّج `.nullsfirst` بس، و`DESC` في بوستجرس
        # افتراضيه NULLS FIRST — يعني ليد `assigned_at` بتاعه فاضي كان
        # هيطلع **فوق** اللي وصل الموظف حالاً. (اتقاس على الإنتاج
        # بـ`inspect.getsource`، مش تخمين.)
        #
        # الضمانة إن الحالة دي مالهاش وجود: تريجر
        # `trg_stamp_lead_assigned_at` في القاعدة بيختم كل ليد متعيّن.
        # شوف migrations/lead_assigned_at_always_set.sql.
        if is_admin:
            query = query.order('created_at', desc=True)
        else:
            query = query.order('assigned_at', desc=True)
            query = query.order('created_at', desc=True)
        query = query.range(*request.page_range)

        result = query.execute()
        try:
            _lead_ids = [l['id'] for l in (result.data or []) if l.get('id')]
            if _lead_ids:
                _pn = db.table('lead_notes').select('lead_id, note_text, created_at').eq('is_pinned', True).in_('lead_id', _lead_ids).order('created_at', desc=True).execute()
                _pmap = {}
                for _n in (_pn.data or []):
                    _lid = _n.get('lead_id')
                    if _lid and _lid not in _pmap:
                        _pmap[_lid] = _n.get('note_text')
                for _l in result.data:
                    _l['pinned_note'] = _pmap.get(_l.get('id'))
        except Exception:
            logger.debug('عطل مكتوم في app.py:788', exc_info=True)
        # ⚠️ الإخفاء في السيرفر مش في الواجهة: اللي مابيوصلش
        # المتصفح مايتسرّبش. الكشف بيبقى ليد بليد من
        # `/api/leads/<id>/contact` وبيتسجّل.
        if contact_privacy.masking_enabled() and not is_accounts_owner(request.user_id):
            contact_privacy.mask_rows(result.data)
        return success_response({
            'leads': result.data,
            'total': getattr(result, 'count', None),
            'page': page,
            'per_page': per_page,
            'is_admin_view': is_admin,
        })
    except Exception as e:
        return error_response(f"Lead Retrieval Error: {str(e)}", 500)


def _partner_can_access_lead(lead_id, user_id, owner_id):
    """هل الليد متشارك مع user_id عبر شراكة نشطة مع صاحب الليد؟"""
    try:
        if not owner_id or owner_id == user_id:
            return False
        res = db.table('partnerships').select('id, share_all, requester_id, partner_id').eq('status', 'active').execute()
        p = None
        for row in (res.data or []):
            ids = {row.get('requester_id'), row.get('partner_id')}
            if user_id in ids and owner_id in ids:
                p = row
                break
        if not p:
            return False
        if p.get('share_all'):
            return True
        sh = db.table('shared_leads').select('id').eq('partnership_id', p['id']).eq('lead_id', lead_id).execute()
        return bool(sh.data)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:819)', exc_info=True)
        return False


# ═══════════════════════════════════════════════════════════════════
#  حارس الليد — فحص الملكية على مستوى الكائن (OWASP API1 / BOLA)
# ═══════════════════════════════════════════════════════════════════
#  @require_auth بيجاوب على سؤال "إنت مين؟" بس. الحارس ده بيجاوب
#  على "الليد ده بتاعك؟" — وده اللي كان ناقص.
#
#  الكود كان معتمد على RLS في القاعدة (شوف التعليق القديم في
#  get_lead_history)، لكن schema_local.sql مفيهوش أي policy مفعّلة
#  و PostgREST شغّال بدور مالك الجداول. يعني مفيش أي طبقة تانية.
#
#  القاعدة نفسها اللي في change_lead_status بالظبط — متكرّرة كانت
#  في مسارين بس، دلوقتي بقت دالة واحدة كل المسارات بتناديها.

def lead_guard(lead_id):
    """
    بيرجّع None لو المستخدم مسموح له بالليد، أو رد خطأ جاهز لو لأ.

    الاستخدام في أول المسار:
        blocked = lead_guard(lead_id)
        if blocked:
            return blocked

    مسموح لـ: الأدمن والمانيجر (كل الليدز) · صاحب الليد · الشريك
    بشراكة نشطة. الباقي 403.

    بيفشل **مغلق**: أي خطأ في القراءة = ممنوع، مش مسموح. الليد
    فيه بيانات عميل (تليفون وميزانية) فالفشل المفتوح هنا يساوي
    تسريب.
    """
    if _my_role() in ('admin', 'manager', 'owner'):
        return None
    try:
        owner = db.table('leads').select('assigned_to').eq(
            'id', lead_id).single().execute()
    except Exception:
        return error_response('الليد غير موجود', 404)
    if not owner.data:
        return error_response('الليد غير موجود', 404)

    owner_id = owner.data.get('assigned_to')
    if owner_id and owner_id == request.user_id:
        return None
    if _partner_can_access_lead(lead_id, request.user_id, owner_id):
        return None
    return error_response('الليد ده مش متاح ليك — اطلب من الأدمن يعيّنه لك', 403)


@app.route('/api/leads/<lead_id>', methods=['GET'])
@require_auth
def get_lead(lead_id):
    """تفاصيل ليد واحد مع تاريخ التواصل"""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        lead = db.table('leads').select(
            '*, projects(name, slug)'
        ).eq('id', lead_id).single().execute()
    except Exception:
        try:
            lead = db.table('leads').select('*').eq('id', lead_id).single().execute()
        except Exception:
            return error_response('الليد غير موجود', 404)

    actions_data, messages_data = [], []
    try:
        actions = db.table('actions_log').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(20).execute()
        actions_data = actions.data or []
    except Exception:
        logger.debug('عطل مكتوم في app.py:893', exc_info=True)
    try:
        messages = db.table('whatsapp_messages').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(50).execute()
        messages_data = messages.data or []
    except Exception:
        logger.debug('عطل مكتوم في app.py:900', exc_info=True)

    # ── الملاحظات (lead_notes) عشان تظهر في التايملاين ──
    notes_data = []
    with quiet():
        nt = db.table('lead_notes').select(
            '*, employees(full_name, avatar_url)'
        ).eq('lead_id', lead_id).order('is_pinned', desc=True).order(
            'created_at', desc=True
        ).execute()
        notes_data = nt.data or []

    # ── الموظفين اللي العميل اتحوّل لهم أو كلّموه ──
    ld = lead.data or {}
    phone_key = ld.get('phone_clean') or ld.get('phone')
    handoffs_data = []
    with quiet():
        if phone_key:
            ho = db.table('lead_handoffs').select(
                'employee_id, status, created_at'
            ).eq('customer_phone', phone_key).order('created_at', desc=True).execute()
            handoffs_data = ho.data or []

    emp_ids = set()
    for h in handoffs_data:
        if h.get('employee_id'):
            emp_ids.add(h['employee_id'])
    for a in actions_data:
        if a.get('employee_id'):
            emp_ids.add(a['employee_id'])
    if ld.get('assigned_to'):
        emp_ids.add(ld['assigned_to'])

    emp_map = {}
    with quiet():
        if emp_ids:
            er = db.table('employees').select('id, full_name, role, whatsapp').in_(
                'id', list(emp_ids)).execute()
            for e in (er.data or []):
                emp_map[e['id']] = e

    handlers, seen = [], set()
    for h in handoffs_data:
        eid = h.get('employee_id')
        if not eid or eid in seen:
            continue
        seen.add(eid)
        e = emp_map.get(eid, {})
        handlers.append({
            'id': eid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
            'whatsapp': e.get('whatsapp'), 'status': h.get('status'),
            'at': h.get('created_at'), 'via': 'تحويل',
        })
    aid = ld.get('assigned_to')
    if aid and aid not in seen:
        seen.add(aid)
        e = emp_map.get(aid, {})
        handlers.append({
            'id': aid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
            'whatsapp': e.get('whatsapp'), 'status': 'assigned', 'at': None, 'via': 'مسند',
        })
    for a in actions_data:
        eid = a.get('employee_id')
        if eid and eid not in seen:
            seen.add(eid)
            e = emp_map.get(eid, {})
            handlers.append({
                'id': eid, 'name': e.get('full_name') or '—', 'role': e.get('role'),
                'whatsapp': e.get('whatsapp'), 'status': None,
                'at': a.get('created_at'), 'via': 'تواصل',
            })

    assigned_name = emp_map.get(aid, {}).get('full_name') if aid else None

    # ── مين فتح العميل ده وإمتى ──
    # بيتقرا **قبل** ما نسجّل فتحة اللي بيفتح دلوقتي، عشان مايشوفش
    # نفسه في القايمة كل مرة يفتح.
    views = _lead_views(lead_id)
    _record_lead_view(lead_id)

    if contact_privacy.masking_enabled() and not is_accounts_owner(request.user_id):
        contact_privacy.mask_row(lead.data)

    return jsonify({
        'lead': lead.data,
        'actions': actions_data,
        'messages': messages_data,
        'notes': notes_data,
        'handlers': handlers,
        'assigned_name': assigned_name,
        'views': views,
    })


# ═══════════════════════════════════════════════════════════════
#  مين فتح العميل
# ═══════════════════════════════════════════════════════════════
#  ⚠️ **ده سجل على ناس، فمكتوب بحرص.**
#
#  الفايدة الحقيقية: عميل جديد يدخل ومحدش يفتحه = مشكلة توزيع.
#  عميل اتفتح ٥ مرات ومحصلش اتصال = مشكلة متابعة. الاتنين دول
#  مكانش فيه طريقة تفرّق بينهم.
#
#  ولأنه سجل على ناس، **الفتحة مش عمل**. مافيش XP ولا نقط عليها،
#  وماتتحسبش «متابعة». لو اتحسبت، أسرع طريقة يبقى الموظف شاطر
#  إنه يفتح ويقفل — وساعتها الرقم يبقى بيقيس الفتح مش الشغل.

_VIEW_DEDUPE_MIN = 30


def _record_lead_view(lead_id):
    """
    يسجّل إن المستخدم الحالي فتح الليد.

    **بيدمج الفتحات المتقاربة** (٣٠ دقيقة): الموظف بيفتح ويقفل
    ويرجع وهو بيشتغل على نفس العميل. من غير الدمج، جلسة شغل
    واحدة بتبان ١٢ فتحة والسجل يبقى ضوضاء.
    """
    uid = getattr(request, 'user_id', None)
    if not uid:
        return
    try:
        cutoff = (datetime.utcnow() - timedelta(minutes=_VIEW_DEDUPE_MIN)).isoformat()
        recent = db.table('lead_views').select('id, view_count').eq(
            'lead_id', lead_id).eq('employee_id', uid).gte(
            'viewed_at', cutoff).order('viewed_at', desc=True).limit(1).execute().data or []
        if recent:
            db.table('lead_views').update({
                'viewed_at': datetime.utcnow().isoformat(),
                'view_count': (recent[0].get('view_count') or 1) + 1,
            }).eq('id', recent[0]['id']).execute()
        else:
            db.table('lead_views').insert({
                'lead_id': lead_id, 'employee_id': uid,
                'viewed_at': datetime.utcnow().isoformat(), 'view_count': 1,
            }).execute()
    except Exception as e:
        # ⚠️ فشل التسجيل **ممنوع** يمنع الموظف من فتح العميل. ده
        # سجل مساعد، مش شرط للشغل. بس بيتكتب في اللوج — عشان
        # «السجل فاضي» يبقى سؤال ليه إجابة.
        logger.warning('تعذّر تسجيل فتح الليد %s: %s', lead_id, e)


def _lead_views(lead_id, limit=20):
    """مين فتح الليد ده وإمتى — الأحدث الأول."""
    try:
        rows = db.table('lead_views').select(
            'employee_id, viewed_at, view_count'
        ).eq('lead_id', lead_id).order('viewed_at', desc=True).limit(limit).execute().data or []
    except Exception as e:
        logger.warning('تعذّر قراءة فتحات الليد %s: %s', lead_id, e)
        return []
    if not rows:
        return []
    names = {}
    with quiet('قراءة أسماء اللي فتحوا الليد'):
        ids = list({r['employee_id'] for r in rows if r.get('employee_id')})
        if ids:
            emps = db.table('employees').select('id, full_name').in_(
                'id', ids).execute().data or []
            names = {e['id']: e.get('full_name') for e in emps}
    return [{
        'employee_id': r.get('employee_id'),
        'name': names.get(r.get('employee_id')) or '—',
        'at': r.get('viewed_at'),
        'times': r.get('view_count') or 1,
    } for r in rows]


@app.route('/api/leads/<lead_id>/status', methods=['PATCH'])
@require_auth
def update_lead_status(lead_id):
    """
    تحديث حالة الليد عن طريق RPC اللي بيعمل:
    - التحقق من صحة التحويل (state machine)
    - تسجيل التاريخ في lead_status_history
    """
    try:
        data = request.json or {}
        new_status = data.get('status')
        reason = data.get('reason')

        valid_statuses = {'new', 'contacted', 'interested', 'meeting_set',
                          'negotiation', 'closed_won', 'closed_lost', 'rejected', 'no_answer', 'hot'}
        if new_status not in valid_statuses:
            return error_response('Invalid lead status provided')

        # ⚠️ **الفرق الوحيد بين التيلي سيلز والمندوب** — وهو هنا.
        #
        # التيلي سيلز بيرث كل صلاحيات المندوب (ROLE_ALIASES)، عشان
        # مانعدّلش ٥١ فحص. الاستثناء الوحيد هو قفل الصفقة: شغله
        # إنه يكلّم ويحجز ميتنج ويحوّل، والقفل شغل المندوب الميداني.
        #
        # المنع عند **نقطة القفل نفسها** مش عند بوابة الشاشة: أي
        # طريق تاني يوصل لـclosed_won بيعدّي من هنا برضه.
        if new_status == 'closed_won' and _my_role() == 'telesales':
            return error_response(
                'التيلي سيلز مايقفلش صفقات — حوّل الليد لمندوب مبيعات', 403)

        # تحقق إن الليد مخصص للموظف
        owner = db.table('leads').select('assigned_to, status').eq(
            'id', lead_id
        ).single().execute()
        if not owner.data:
            return error_response('Lead not found', 404)
        if owner.data['assigned_to'] != request.user_id:
            # الأدمن والمانيجر يقدروا يغيروا حالة أي ليد — الموظف بس المقيّد بليداته
            try:
                emp = db.table('employees').select('role').eq(
                    'id', request.user_id).single().execute()
                role = (emp.data or {}).get('role')
            except Exception:
                role = None
            if role not in ('admin', 'manager', 'owner') and not _partner_can_access_lead(lead_id, request.user_id, owner.data.get('assigned_to')):
                return error_response('الليد ده مش متعيّن ليك — اطلب من الأدمن يعيّنه لك الأول', 403)

        # لو الحالة زي ما هي — مفيش حاجة تتعمل (بدل ما الـ RPC يرفضها بـ invalid_transition)
        if owner.data.get('status') == new_status:
            return success_response({'status': new_status, 'unchanged': True},
                                    'الحالة محفوظة بالفعل — مفيش تغيير')

        result = db.rpc('change_lead_status', {
            'p_lead_id':     lead_id,
            'p_employee_id': request.user_id,
            'p_new_status':  new_status,
            'p_reason':      reason,
        }).execute()

        payload = result.data or {}
        if payload.get('error'):
            # رسالة عربية مفهومة بدل JSON خام
            _ar = {'new': 'جديد', 'contacted': 'اتواصل', 'interested': 'مهتم',
                   'meeting_set': 'ميتنج', 'negotiation': 'تفاوض',
                   'closed_won': 'فاز', 'closed_lost': 'خسارة', 'rejected': 'رافض التواصل'}
            if payload.get('error') == 'invalid_transition':
                msg = 'لا يمكن تحويل الحالة من "{}" إلى "{}"'.format(
                    _ar.get(payload.get('from'), payload.get('from')),
                    _ar.get(payload.get('to'), payload.get('to')))
                return error_response(msg, 400)
            return error_response(str(payload.get('error')), 400)

        # سجل الأكشن في actions_log عشان الـ quests والإحصائيات
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'status_changed',
            'xp_earned':   0,
            'coins_earned': 0,
            'details':     payload,
            'ref_type':    'lead_status',
        }).execute()

        # Trigger ML scoring in background thread
        threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()

        _public_feed(request.user_id, 'status_changed', 'غيّر حالة ليد', '🔄', lead_id)
        return success_response(payload, 'Lead status updated successfully')
    except Exception as e:
        return error_response(f"Lead Update Error: {str(e)}", 500)


def _public_feed(employee_id, event_type, title, icon='📌', lead_id=None):
    """كتابة حركة في نشاط الأدمن اللحظي."""
    try:
        _emp = db.table('employees').select('full_name').eq('id', employee_id).single().execute()
        _nm = (_emp.data or {}).get('full_name') or 'موظف'
        db.table('activity_feed').insert({
            'employee_id': employee_id, 'event_type': event_type,
            'title': f'{icon} {_nm}: {title}', 'message': '', 'icon': icon,
            'is_public': True, 'metadata': {'lead_id': lead_id} if lead_id else {},
        }).execute()
    except Exception:
        logger.debug('عطل مكتوم في app.py:1075', exc_info=True)


def notify_lead_assigned(employee_id, lead_name=None, lead_phone=None, lead_id=None):
    """🔔 إشعار للموظف لما يتعين له ليد: صف في activity_feed (بيوصل لحظياً
    عبر Realtime + جرس التطبيق) + Web Push حقيقي بيرن حتى والتطبيق مقفول."""
    if not employee_id:
        return
    label = lead_name or lead_phone or 'ليد جديد'
    with quiet():
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type':  'lead_assigned',
            'title':       f'📋 ليد جديد اتعين ليك: {label}',
            'message':     lead_phone or '',
            'icon':        '📋',
            'is_public':   False,
            'metadata':    {'lead_id': lead_id},
        }).execute()
    with quiet():
        send_push_to_employee(employee_id, '📋 ليد جديد', f'اتعين ليك: {label}')


@app.route('/api/leads/<lead_id>/followup', methods=['PATCH'])
@require_auth
def set_lead_followup(lead_id):
    """⏰ مؤقّت المتابعة: الموظف يحدد عدد أيام — لو خلصت من غير أي أكشن على
    الليد، بيتسحب تلقائياً ويتعين لموظف تاني (عن طريق followup-sweep)."""
    try:
        body = request.get_json() or {}
        days = body.get('days')

        lead = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
        if not lead.data:
            return error_response('الليد غير موجود', 404)
        if lead.data['assigned_to'] != request.user_id:
            try:
                emp = db.table('employees').select('role').eq(
                    'id', request.user_id).single().execute()
                role = (emp.data or {}).get('role')
            except Exception:
                role = None
            if role not in ('admin', 'manager', 'owner'):
                return error_response('الليد ده مش متعيّن ليك', 403)

        if not days:
            # إلغاء المؤقّت
            db.table('leads').update({
                'followup_deadline': None, 'followup_set_at': None,
            }).eq('id', lead_id).execute()
            return success_response({'cancelled': True}, 'تم إلغاء المؤقّت')

        days = int(days)
        if days < 1 or days > 60:
            return error_response('المدة لازم تكون من يوم لـ 60 يوم', 400)
        deadline = (datetime.utcnow() + timedelta(days=days)).isoformat()
        db.table('leads').update({
            'followup_deadline': deadline,
            'followup_set_at': datetime.utcnow().isoformat(),
        }).eq('id', lead_id).execute()
        return success_response({'followup_deadline': deadline, 'days': days},
                                'تم ضبط مؤقّت المتابعة ⏰')
    except Exception as e:
        return error_response(f'Followup Error: {str(e)}', 500)


# مركز التقارير — مصدر واحد لكل تقرير قابل للتصدير.
#
# ⚠️ كانت كل شاشة بتعمل تصديرها بنفسها من البيانات اللي قدامها في
# المتصفح — يعني التقرير بيطلع بالصفحة المعروضة بس (٢٥ صف)، وناقص
# أي عمود مش معروض في الجدول. وأقسام كتير (العمليات، العقارات،
# المشاريع، المطورين، البوت) ماكانش ليها تصدير أصلاً. المصدر هنا
# بيرجّع البيانات كاملة من القاعدة مباشرة، فالتقرير بيبقى كل الصفوف
# وكل الأعمدة مهما كان المعروض على الشاشة.

# ⚠️ القيم في القاعدة إنجليزية (`closed_won`, `facebook_lead_ad`,
# `due`) — وده صح للتخزين، غلط في تقرير بيتبعت لمحاسب أو مدير.
# التقرير كان بيطلعها زي ما هي فاللي بيقراه بيترجم في دماغه أو
# بيتجاهل العمود. الترجمة هنا مكانها الصح: وقت بناء التقرير.
_RPT_STATUS = {
    'new': 'جديد', 'contacted': 'تم التواصل', 'interested': 'مهتم',
    'meeting_set': 'ميتنج محدد', 'negotiation': 'تفاوض', 'closed_won': 'فاز',
    'closed_lost': 'خسارة', 'no_answer': 'لم يرد', 'not_interested': 'غير مهتم',
    'rejected': 'مرفوض', 'junk': 'غير صالح', 'qualified': 'مؤهل',
    'callback': 'معاودة اتصال', 'follow_up': 'متابعة',
    'pending': 'معلّق', 'approved': 'معتمد', 'completed': 'مكتمل',
    'cancelled': 'ملغي', 'paid': 'مدفوع', 'due': 'مستحق',
    'collected': 'محصّل', 'partial': 'جزئي', 'overdue': 'متأخر',
    'present': 'حاضر', 'late': 'متأخر', 'absent': 'غائب',
    'available': 'متاح', 'reserved': 'محجوز', 'sold': 'مباع',
    'rented': 'مؤجّر', 'off_market': 'خارج السوق',
    'upcoming': 'قادم', 'active': 'نشط',
}
_RPT_SOURCE = {
    'facebook_lead_ad': 'إعلان فيسبوك', 'whatsapp_bot': 'بوت واتساب',
    'whatsapp': 'واتساب', 'website': 'الموقع', 'manual': 'يدوي',
    'import': 'استيراد', 'referral': 'ترشيح', 'walk_in': 'زيارة مباشرة',
    'instagram': 'إنستجرام', 'google': 'جوجل', 'propertyfinder': 'بروبرتي فايندر',
}
_RPT_QUALITY = {'hot': 'ساخن', 'warm': 'دافئ', 'cold': 'بارد', 'unknown': 'غير محدد'}
_RPT_MISC = {
    'sale': 'بيع', 'rent': 'إيجار', 'cash': 'كاش', 'bank': 'تحويل بنكي',
    'cheque': 'شيك', 'card': 'بطاقة', 'transport': 'مواصلات',
    'company': 'شركة', 'individual': 'فرد', 'other': 'أخرى',
    'rent_exp': 'إيجار', 'ads': 'إعلانات', 'salary': 'رواتب',
    'utilities': 'مرافق', 'marketing': 'تسويق', 'office': 'مكتب',
    'admin': 'أدمن', 'owner': 'مالك', 'manager': 'مدير',
    'sales_agent': 'مندوب مبيعات', 'telesales': 'تيلي سيلز', 'accountant': 'محاسب',
}


def _ar(v, table=None):
    """يترجم قيمة للعربي لو ليها ترجمة، وإلا يرجّعها زي ما هي."""
    if v in (None, ''):
        return '—'
    k = str(v)
    for t in ([table] if table else [_RPT_STATUS, _RPT_SOURCE, _RPT_QUALITY, _RPT_MISC]):
        if t and k in t:
            return t[k]
    return k


def _money(v):
    """رقم بفواصل — تقرير مالي فيه 503250 بدل 503,250 صعب يتقرا."""
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        return v or '—'
    return f'{n:,.0f}' if n == int(n) else f'{n:,.2f}'


def _breakdown(rows, key_fn, val_fn=None, top=12):
    """توزيع مرتّب تنازليًا — ده اللي بيحوّل كشف صفوف لتقرير."""
    agg = {}
    for r in rows:
        k = key_fn(r) or '—'
        agg[k] = agg.get(k, 0) + (val_fn(r) if val_fn else 1)
    out = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:top]
    return [[k, _money(v) if val_fn else v] for k, v in out]


_REPORT_SECTIONS = {
    'leads':        'الليدز',
    'transactions': 'العمليات والعمولات',
    'expenses':     'المصروفات',
    'revenues':     'الإيرادات',
    'listings':     'العقارات',
    'offplan':      'مشاريع على الخريطة',
    'developers':   'المطورين',
    'owners':       'الملّاك',
    'employees':    'الموظفين والأداء',
    'attendance':   'الحضور',
    'bot':          'محادثات البوت',
}


@app.route('/api/reports/sections', methods=['GET'])
@check_role(['admin', 'manager'])
def report_sections():
    """قايمة التقارير المتاحة — الواجهة بتبني القايمة منها."""
    return success_response({'sections': [
        {'key': k, 'label': v} for k, v in _REPORT_SECTIONS.items()
    ]})


@app.route('/api/reports/section/<name>', methods=['GET'])
@check_role(['admin', 'manager'])
def report_section(name):
    """بيانات تقرير قسم واحد — رؤوس أعمدة + صفوف جاهزة للتصدير.

    الرد موحّد لكل الأقسام (headers + rows + summary)، عشان الواجهة
    تصدّر أي قسم بنفس الكود من غير حالة خاصة لكل واحد — وأي قسم
    جديد يبقى إضافة هنا بس.
    """
    if name not in _REPORT_SECTIONS:
        return error_response('تقرير مش معروف', 404)
    try:
        days = min(max(int(request.args.get('days', 90)), 1), 3650)
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        LIM = 5000

        # ⚠️ **PostgREST بيقصّ عند حد أقصى ومابيقولش.** الليدز ٢٠ ألف صف
        # والتقرير كان بيطلع ٥٠٠٠ — يعني نص البيانات ناقصة والملف
        # شكله سليم، وده أسوأ من تقرير بيفشل: المحاسب بيبني قرار على
        # أرقام ناقصة وهو فاكرها كاملة. الدالة دي بتجيب على دفعات
        # لحد ما الدفعة ترجع أقل من المطلوب (يعني خلصت).
        def fetch_all(build_query, page=1000, cap=60000):
            out = []
            start = 0
            while start < cap:
                chunk = build_query().range(start, start + page - 1).execute().data or []
                out.extend(chunk)
                if len(chunk) < page:
                    break
                start += page
            return out

        def fmt_d(v):
            return (str(v) if v else '')[:10]

        def num(v):
            try:
                return float(v) if v not in (None, '') else 0
            except (TypeError, ValueError):
                # صفر هنا **قيمة افتراضية مقصودة** مش عطل مكتوم: العمود
                # جاي من تصدير Excel وممكن يكون فيه نص زي «-» أو «غير
                # محدد»، والتقرير المفروض يكمل مش يقع. بس بنسجّله عشان
                # لو عمود كامل طلع أصفار نعرف إن ده تحويل فاشل مش بيانات.
                logger.debug('قيمة رقمية مش مقروءة في التقرير: %r — اتحسبت صفر', v)
                return 0

        def emp_map():
            return {e['id']: e.get('full_name') for e in
                    (db.table('employees').select('id, full_name').execute().data or [])}

        headers, rows, summary = [], [], []
        groups = []   # تجميعات التقرير (توزيعات) — بتتعرض تحت الجدول

        if name == 'leads':
            data = fetch_all(lambda: db.table('leads').select(
                'name, phone, email, status, source, quality, lead_score, budget, '
                'property_type, preferred_location, assigned_to, contact_count, created_at'
            ).eq('is_active', True).gte('created_at', cutoff).order('created_at', desc=True))
            emp = emp_map()
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'الحالة', 'المصدر', 'الجودة',
                       'التقييم', 'الميزانية', 'نوع العقار', 'المنطقة', 'الموظف',
                       'مرات التواصل', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('phone') or '—', r.get('email') or '—',
                             _ar(r.get('status'), _RPT_STATUS), _ar(r.get('source'), _RPT_SOURCE),
                             _ar(r.get('quality'), _RPT_QUALITY),
                             r.get('lead_score') or 0, r.get('budget') or '—',
                             r.get('property_type') or '—', r.get('preferred_location') or '—',
                             emp.get(r.get('assigned_to')) or 'غير مسند',
                             r.get('contact_count') or 0, fmt_d(r.get('created_at'))])
            won = sum(1 for r in data if r.get('status') == 'closed_won')
            untouched = sum(1 for r in data if not (r.get('contact_count') or 0))
            unassigned = sum(1 for r in data if not r.get('assigned_to'))
            summary = [f'الإجمالي: {len(data)}',
                       f'فاز: {won}',
                       f'معدل التحويل: {round(won / len(data) * 100, 1) if data else 0}%',
                       f'لم يتواصل معهم أحد: {untouched}',
                       f'غير مسندة: {unassigned}']
            groups = [
                {'title': 'حسب الحالة', 'headers': ['الحالة', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('status'), _RPT_STATUS))},
                {'title': 'حسب المصدر', 'headers': ['المصدر', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('source'), _RPT_SOURCE))},
                {'title': 'حسب الجودة', 'headers': ['الجودة', 'عدد'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('quality'), _RPT_QUALITY))},
                {'title': 'حسب الموظف', 'headers': ['الموظف', 'عدد'],
                 'rows': _breakdown(data, lambda r: emp.get(r.get('assigned_to')) or 'غير مسند')},
                {'title': 'حسب الشهر', 'headers': ['الشهر', 'عدد'],
                 'rows': _breakdown(data, lambda r: str(r.get('created_at') or '')[:7])},
            ]

        elif name == 'transactions':
            data = fetch_all(lambda: db.table('transactions').select(
                'created_at, contract_date, type, amount, commission_rate, commission_amount, '
                'status, payment_status, collected_amount, agent_id'
            ).gte('created_at', cutoff).order('created_at', desc=True))
            emp = emp_map()
            headers = ['#', 'التاريخ', 'تاريخ العقد', 'النوع', 'المبلغ', 'نسبة العمولة%',
                       'العمولة', 'الحالة', 'حالة التحصيل', 'المحصّل', 'الموظف']
            tot = comm = coll = 0
            for i, r in enumerate(data, 1):
                tot += num(r.get('amount'))
                comm += num(r.get('commission_amount'))
                coll += num(r.get('collected_amount'))
                rows.append([i, fmt_d(r.get('created_at')), fmt_d(r.get('contract_date')),
                             _ar(r.get('type'), _RPT_MISC), _money(r.get('amount')),
                             r.get('commission_rate') or 0,
                             _money(r.get('commission_amount')), _ar(r.get('status'), _RPT_STATUS),
                             _ar(r.get('payment_status'), _RPT_STATUS),
                             _money(r.get('collected_amount')),
                             emp.get(r.get('agent_id')) or '—'])
            avg = tot / len(data) if data else 0
            summary = [f'عدد الصفقات: {len(data)}',
                       f'إجمالي المبيعات: {_money(tot)} د.إ',
                       f'إجمالي العمولات: {_money(comm)} د.إ',
                       f'المحصّل: {_money(coll)} د.إ',
                       f'المتبقي: {_money(comm - coll)} د.إ',
                       f'متوسط الصفقة: {_money(avg)} د.إ']
            groups = [
                {'title': 'العمولات حسب الموظف', 'headers': ['الموظف', 'العمولة'],
                 'rows': _breakdown(data, lambda r: emp.get(r.get('agent_id')) or '—',
                                    lambda r: num(r.get('commission_amount')))},
                {'title': 'المبيعات حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: str(r.get('created_at') or '')[:7],
                                    lambda r: num(r.get('amount')))},
                {'title': 'حسب حالة التحصيل', 'headers': ['الحالة', 'العمولة'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('payment_status'), _RPT_STATUS),
                                    lambda r: num(r.get('commission_amount')))},
            ]

        elif name in ('expenses', 'revenues'):
            date_col = 'expense_date' if name == 'expenses' else 'entry_date'
            data = fetch_all(lambda: db.table(name).select('*').gte(
                date_col, fmt_d(cutoff)).order(date_col, desc=True))
            headers = ['#', 'التاريخ', 'البيان', 'الفئة', 'المبلغ', 'العملة',
                       'طريقة الدفع', 'الحالة', 'ملاحظات']
            tot = 0
            for i, r in enumerate(data, 1):
                if r.get('status') != 'cancelled':
                    tot += num(r.get('amount'))
                rows.append([i, fmt_d(r.get(date_col)), r.get('label') or '—',
                             _ar(r.get('category'), _RPT_MISC), _money(r.get('amount')),
                             r.get('currency') or 'AED', _ar(r.get('payment_method'), _RPT_MISC),
                             _ar(r.get('status'), _RPT_STATUS), r.get('note') or ''])
            summary = [f'عدد السجلات: {len(data)}',
                       f'الإجمالي: {_money(tot)} د.إ',
                       f'المتوسط: {_money(tot / len(data) if data else 0)} د.إ']
            groups = [
                {'title': 'حسب الفئة', 'headers': ['الفئة', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: _ar(r.get('category'), _RPT_MISC),
                                    lambda r: num(r.get('amount')))},
                {'title': 'حسب الشهر', 'headers': ['الشهر', 'المبلغ'],
                 'rows': _breakdown(data, lambda r: str(r.get(date_col) or '')[:7],
                                    lambda r: num(r.get('amount')))},
            ]

        elif name == 'listings':
            data = fetch_all(lambda: db.table('listings').select('*').order(
                'created_at', desc=True))
            headers = ['#', 'العنوان', 'النوع', 'الحالة', 'السعر', 'العملة', 'المنطقة',
                       'غرف', 'حمامات', 'المساحة', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('title') or '—', _ar(r.get('listing_type'), _RPT_MISC),
                             _ar(r.get('status'), _RPT_STATUS), _money(r.get('price')),
                             r.get('currency') or 'AED',
                             r.get('location') or r.get('area') or '—',
                             r.get('bedrooms') or '—', r.get('bathrooms') or '—',
                             r.get('area_sqft') or r.get('size') or '—',
                             fmt_d(r.get('created_at'))])
            summary = [f'عدد العقارات: {len(data)}']

        elif name == 'offplan':
            data = db.table('offplan_projects').select('*').order(
                'created_at', desc=True).limit(LIM).execute().data or []
            headers = ['#', 'المشروع', 'المطور', 'المنطقة', 'المدينة', 'الحالة',
                       'وحدات', 'مباع', 'من سعر', 'لسعر', 'التسليم']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('developer') or '—',
                             r.get('location') or '—', r.get('city') or '—',
                             r.get('status') or '—', r.get('total_units') or '—',
                             r.get('sold_units') or 0, num(r.get('price_from')),
                             num(r.get('price_to')), fmt_d(r.get('handover_date'))])
            summary = [f'عدد المشاريع: {len(data)}']

        elif name == 'developers':
            data = fetch_all(lambda: db.table('developers').select('*').order('name'))
            headers = ['#', 'الاسم', 'التليفون', 'الإيميل', 'الموقع', 'نسبة العمولة%']
            for i, r in enumerate(data, 1):
                rate = r.get('default_commission_rate')
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', r.get('website') or '—',
                             rate if rate is not None else '—'])
            summary = [f'عدد المطورين: {len(data)}']

        elif name == 'owners':
            data = db.table('owners').select('*').order(
                'created_at', desc=True).limit(LIM).execute().data or []
            headers = ['#', 'الاسم', 'الموبايل', 'الإيميل', 'النوع', 'الجنسية', 'التاريخ']
            for i, r in enumerate(data, 1):
                rows.append([i, r.get('name') or '—', r.get('phone') or '—',
                             r.get('email') or '—', _ar(r.get('type'), _RPT_MISC),
                             r.get('nationality') or '—', fmt_d(r.get('created_at'))])
            summary = [f'عدد الملّاك: {len(data)}']

        elif name == 'employees':
            emps = db.table('employees').select(
                'id, full_name, email, role, title, level, total_xp'
            ).eq('is_active', True).execute().data or []
            acts = db.table('actions_log').select('employee_id').gte(
                'created_at', cutoff).limit(LIM).execute().data or []
            txs = db.table('transactions').select('agent_id, commission_amount').gte(
                'created_at', cutoff).eq('status', 'completed').limit(LIM).execute().data or []
            act_n, deal_n, comm_n = {}, {}, {}
            for a in acts:
                k = a.get('employee_id')
                act_n[k] = act_n.get(k, 0) + 1
            for t in txs:
                k = t.get('agent_id')
                deal_n[k] = deal_n.get(k, 0) + 1
                comm_n[k] = comm_n.get(k, 0) + num(t.get('commission_amount'))
            headers = ['#', 'الاسم', 'الإيميل', 'الدور', 'اللقب', 'المستوى', 'XP',
                       'حركات الفترة', 'صفقات الفترة', 'عمولات الفترة']
            for i, e in enumerate(emps, 1):
                rows.append([i, e.get('full_name') or '—', e.get('email') or '—',
                             _ar(e.get('role'), _RPT_MISC), e.get('title') or '—',
                             e.get('level') or 1, e.get('total_xp') or 0,
                             act_n.get(e['id'], 0), deal_n.get(e['id'], 0),
                             _money(comm_n.get(e['id'], 0))])
            summary = [f'عدد الموظفين: {len(emps)}',
                       f'إجمالي الصفقات: {sum(deal_n.values())}',
                       f'إجمالي العمولات: {_money(sum(comm_n.values()))} د.إ']

        elif name == 'attendance':
            data = fetch_all(lambda: db.table('attendance').select('*').gte(
                'date', fmt_d(cutoff)).order('date', desc=True))
            emp = emp_map()
            headers = ['#', 'التاريخ', 'الموظف', 'الحضور', 'الانصراف', 'الساعات', 'الحالة']
            for i, r in enumerate(data, 1):
                ci = str(r.get('check_in') or '')
                co = str(r.get('check_out') or '')
                rows.append([i, fmt_d(r.get('date')), emp.get(r.get('employee_id')) or '—',
                             ci[11:16] if len(ci) > 15 else '—',
                             co[11:16] if len(co) > 15 else '—',
                             r.get('hours_worked') or '—', _ar(r.get('status'), _RPT_STATUS)])
            late = sum(1 for r in data if r.get('status') == 'late')
            summary = [f'عدد السجلات: {len(data)}', f'متأخر: {late}']
            groups = [{'title': 'حسب الحالة', 'headers': ['الحالة', 'عدد'],
                       'rows': _breakdown(data, lambda r: _ar(r.get('status'), _RPT_STATUS))}]

        elif name == 'bot':
            data = fetch_all(lambda: db.table('bot_messages').select(
                'role, bot_name, content, is_fallback, handoff, created_at'
            ).gte('created_at', cutoff).order('created_at', desc=True))
            headers = ['#', 'التاريخ', 'الطرف', 'البوت', 'الرسالة', 'احتياطي؟', 'تحويل؟']
            for i, r in enumerate(data, 1):
                rows.append([i, str(r.get('created_at') or '')[:16],
                             'عميل' if r.get('role') == 'user' else 'بوت',
                             r.get('bot_name') or '—', (r.get('content') or '')[:300],
                             'نعم' if r.get('is_fallback') else 'لا',
                             'نعم' if r.get('handoff') else 'لا'])
            summary = [f'عدد الرسائل: {len(data)}']

        return success_response({
            'section': name, 'label': _REPORT_SECTIONS[name],
            'headers': headers, 'rows': rows, 'summary': summary,
            'groups': groups, 'count': len(rows), 'period_days': days,
        })
    except Exception as e:
        return error_response('خطأ: ' + str(e), 500)


@app.route('/api/reports/master', methods=['GET'])
@check_role(['admin', 'manager'])
def master_report():
    """التقرير الشامل: مالي (إيراد/مصروف/صافي ربح) + ليدز (حسب الحالة
    والمصدر) + أداء كل موظف (٣٠ يوم) — الأونر والأدمن والمدير بس.
    غرضه الربط بين الأقسام في مكان واحد قابل للتصدير، مش تكرار
    لشاشات الحسابات/الليدز المنفصلة.
    """
    try:
        from collections import defaultdict

        # ── المالية (نفس منطق ledger-overview) ──
        rev = db.table('revenues').select('amount, status, category').limit(5000).execute().data or []
        exp = db.table('expenses').select('amount, status, category').limit(5000).execute().data or []
        rev_total = sum(float(r.get('amount') or 0) for r in rev if r.get('status') != 'cancelled')
        exp_total = sum(float(e.get('amount') or 0) for e in exp if e.get('status') != 'cancelled')
        exp_by_cat = defaultdict(float)
        for e in exp:
            if e.get('status') != 'cancelled':
                exp_by_cat[e.get('category') or 'other'] += float(e.get('amount') or 0)

        # ── الليدز حسب الحالة والمصدر ──
        leads = db.table('leads').select('status, source').eq('is_active', True).limit(10000).execute().data or []
        by_status = defaultdict(int); by_source = defaultdict(int)
        for ld in leads:
            by_status[ld.get('status') or 'new'] += 1
            by_source[ld.get('source') or 'غير محدد'] += 1

        # ── أداء الموظفين آخر ٣٠ يوم ──
        cutoff = (datetime.utcnow() - timedelta(days=30)).isoformat()
        agents = db.table('employees').select('id, full_name, role').in_(
            'role', ['sales_agent', 'telesales']).eq('is_active', True).execute().data or []
        actions = db.table('actions_log').select('employee_id, xp_earned').gte(
            'created_at', cutoff).execute().data or []
        deals = db.table('transactions').select('agent_id, commission_amount').gte(
            'created_at', cutoff).eq('status', 'completed').execute().data or []
        stats = {a['id']: {'name': a['full_name'], 'xp': 0, 'actions': 0, 'deals': 0, 'commission': 0.0} for a in agents}
        for row in actions:
            s = stats.get(row.get('employee_id'))
            if s:
                s['xp'] += row.get('xp_earned') or 0
                s['actions'] += 1
        for row in deals:
            s = stats.get(row.get('agent_id'))
            if s:
                s['deals'] += 1
                s['commission'] += float(row.get('commission_amount') or 0)

        return success_response({
            'financial': {
                'revenue_total': round(rev_total, 2), 'expense_total': round(exp_total, 2),
                'net_profit': round(rev_total - exp_total, 2),
                'expense_by_category': dict(exp_by_cat),
            },
            'leads': {
                'total': len(leads), 'by_status': dict(by_status), 'by_source': dict(by_source),
            },
            'employees': sorted(stats.values(), key=lambda x: x['commission'], reverse=True),
            'period_days': 30,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/reports/weekly-performance', methods=['GET'])
@check_role(['admin', 'manager'])
def weekly_performance_report():
    """أداء كل مندوب في آخر ٧ أيام مقابل متوسط الفريق — شاشة يفتحها
    المدير/الأدمن وقت ما يحب، مش بس لما ييجي الإشعار."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=7)).isoformat()
        agents = db.table('employees').select('id, full_name').in_(
            'role', ['sales_agent', 'telesales']).eq('is_active', True).execute().data or []
        actions = db.table('actions_log').select('employee_id, xp_earned').gte(
            'created_at', cutoff).execute().data or []
        deals = db.table('transactions').select('agent_id, commission_amount').gte(
            'created_at', cutoff).eq('status', 'completed').execute().data or []

        stats = {a['id']: {'employee_id': a['id'], 'name': a['full_name'],
                            'xp': 0, 'actions': 0, 'deals': 0, 'commission': 0.0} for a in agents}
        for row in actions:
            s = stats.get(row.get('employee_id'))
            if s:
                s['xp'] += row.get('xp_earned') or 0
                s['actions'] += 1
        for row in deals:
            s = stats.get(row.get('agent_id'))
            if s:
                s['deals'] += 1
                s['commission'] += float(row.get('commission_amount') or 0)

        rows = list(stats.values())
        n = len(rows) or 1
        avg = {
            'xp': round(sum(r['xp'] for r in rows) / n, 1),
            'actions': round(sum(r['actions'] for r in rows) / n, 1),
            'deals': round(sum(r['deals'] for r in rows) / n, 2),
            'commission': round(sum(r['commission'] for r in rows) / n, 2),
        }
        rows.sort(key=lambda r: r['xp'], reverse=True)
        return success_response({'agents': rows, 'average': avg, 'period_days': 7})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/reports/weekly-performance/notify', methods=['POST'])
def weekly_performance_notify():
    """بيبعت تنبيه أسبوعي لكل أدمن/مدير إن تقرير الأداء جاهز — التقرير
    نفسه بيتفتح من الشاشة وقت ما حد يحب، ده بس تذكير. محمي بـCRON_SECRET."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret or not hmac.compare_digest(request.headers.get('X-Cron-Secret', ''), secret):
        return error_response('forbidden', 403)
    try:
        managers = db.table('employees').select('id').in_(
            'role', ['admin', 'manager']).eq('is_active', True).execute().data or []
        title = '📊 التقرير الأسبوعي لأداء الفريق جاهز — افتحه من التقارير'
        for m in managers:
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': m['id'], 'event_type': 'weekly_performance_ready',
                    'title': title, 'message': '', 'icon': '📊', 'is_public': False,
                }).execute()
                send_push_to_employee(m['id'], '📊 التقرير الأسبوعي جاهز', title)
        return success_response({'notified': len(managers)})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/leads/followup-sweep', methods=['POST'])
def followup_sweep():
    """يلف على الليدز اللي مؤقّتها خلص: لو فيه أكشن خلال المدة بيلغي المؤقّت بس،
    ولو مفيش — بيسحب الليد ويعيّنه لأقل موظف نشط تحميلاً.
    السبب بيتسجل في admin_audit_log بس (مش بيظهر في صفحة الموظف الجديد).
    محمي بـ CRON_SECRET أو دور admin."""
    secret = os.getenv('CRON_SECRET', '')
    authorized = bool(secret) and request.headers.get('X-Cron-Secret', '') == secret
    if not authorized:
        try:
            auth = request.headers.get('Authorization', '').replace('Bearer ', '')
            user = supabase.auth.get_user(auth)
            emp = db.table('employees').select('role').eq('id', user.user.id).single().execute()
            authorized = (emp.data or {}).get('role') in ('admin', 'owner')
        except Exception:
            authorized = False
    if not authorized:
        return error_response('forbidden', 403)

    # ⚠️ ده أكتر مسار بيسحب ليدز من تحت إيد الموظف. في وضع المراقبة
    # بنلغي المؤقّتات المنتهية بس ومابنسحبش حاجة — الوكيل بيتفرّج.
    observing = agent_is_observing()

    try:
        now_iso = datetime.utcnow().isoformat()
        expired = db.table('leads').select(
            'id, name, assigned_to, followup_set_at, followup_deadline'
        # ⚠️ `.neq('assigned_to', None)` كان بيتحوّل لسترنج `"None"` في
        # الكويري، وPostgREST بيرفض مقارنة uuid بكلمة → 400 → 500 كل ساعة.
        ).lt('followup_deadline', now_iso).not_.is_(
            'assigned_to', 'null').limit(200).execute()

        reassigned, cleared = [], 0
        agents_res = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute()
        agents = agents_res.data or []

        # ⚠️ **حِمل المناديب بيتحسب مرة واحدة، مش جوّه اللوب.**
        #
        # كان الاستعلام ده جوّه اللوب — يعني لكل ليد منتهي مؤقّته
        # بنسحب **كل** الليدز المفتوحة للفريق كله من الداتابيز.
        # ٢٠٠ ليد × ١٠ آلاف صف = مليونين صف في طلب واحد، وكلهم
        # بيرجّعوا نفس النتيجة تقريباً.
        #
        # بنعدّ مرة واحدة، وبنزوّد العدّاد محلياً بعد كل تعيين —
        # فالتوزيع بيفضل متوازن زي ما كان من غير أي استعلام إضافي.
        load = {}
        try:
            all_open = db.table('leads').select('assigned_to').in_(
                'assigned_to', [a['id'] for a in agents]).not_.in_(
                'status', ['closed_won', 'closed_lost']).execute()
            for r in (all_open.data or []):
                load[r['assigned_to']] = load.get(r['assigned_to'], 0) + 1
        except Exception:
            # الحِمل مش معروف → الترتيب بيبقى بترتيب الجدول. التعيين
            # لسه بيتم؛ اللي بيضيع هو التوازن بس.
            logger.warning('followup-sweep: تعذّر حساب حِمل المناديب', exc_info=True)

        for ld in (expired.data or []):
            old_emp = ld['assigned_to']
            # هل فيه أي أكشن من الموظف على الليد بعد ما المؤقّت اتضبط؟
            acted = False
            try:
                acts = db.table('actions_log').select('id').eq(
                    'lead_id', ld['id']).eq('employee_id', old_emp).gt(
                    'created_at', ld.get('followup_set_at') or '1970-01-01'
                ).limit(1).execute()
                acted = bool(acts.data)
            except Exception:
                acted = True  # في الشك، ما نسحبش

            if acted or observing:
                db.table('leads').update({
                    'followup_deadline': None, 'followup_set_at': None,
                }).eq('id', ld['id']).execute()
                cleared += 1
                continue

            # اختار موظف تاني (أقل واحد عنده ليدز مفتوحة)
            candidates = [a for a in agents if a['id'] != old_emp]
            if not candidates:
                continue
            new_agent = min(candidates, key=lambda a: load.get(a['id'], 0))
            # العدّاد بيتحدّث محلياً عشان الليد اللي بعده مايروحش لنفس
            # الواحد. من غير السطر ده كل الـ٢٠٠ ليد كانوا هيروحوا
            # لأقل مندوب واحد.
            load[new_agent['id']] = load.get(new_agent['id'], 0) + 1

            db.table('leads').update({
                'assigned_to': new_agent['id'],
                'followup_deadline': None, 'followup_set_at': None,
            }).eq('id', ld['id']).execute()

            # 🔔 إشعار محايد للموظف الجديد (من غير أي إشارة إنه كان مع حد قبله)
            notify_lead_assigned(new_agent['id'], ld.get('name'), None, ld['id'])

            # السبب يتسجل للأدمن بس — مفيش أي أثر في صفحة الموظف الجديد
            old_name = next((a['full_name'] for a in agents if a['id'] == old_emp), None)
            if not old_name:
                try:
                    oe = db.table('employees').select('full_name').eq('id', old_emp).single().execute()
                    old_name = (oe.data or {}).get('full_name') or '—'
                except Exception:
                    old_name = '—'
            with quiet():
                db.table('admin_audit_log').insert({
                    'admin_id': None,
                    'action': 'lead_auto_reassigned',
                    'target_type': 'lead',
                    'target_id': ld['id'],
                    'details': {
                        'lead_name': ld.get('name'),
                        'from': old_name, 'from_id': old_emp,
                        'to': new_agent['full_name'], 'to_id': new_agent['id'],
                        'reason': '⏰ انتهى مؤقّت المتابعة بدون أي أكشن من الموظف',
                    },
                }).execute()
            reassigned.append({'lead': ld.get('name'), 'from': old_name, 'to': new_agent['full_name']})

        if observing:
            return success_response(
                {'reassigned': [], 'timers_cleared': cleared, 'observing': True},
                f'⏸️ وضع المراقبة — مسحبناش أي ليد، ألغينا {cleared} مؤقّت بس')
        return success_response({'reassigned': reassigned, 'timers_cleared': cleared},
                                f'سحب {len(reassigned)} وليد، ألغى {cleared} مؤقّت (فيه أكشن)')
    except Exception as e:
        return error_response(f'Sweep Error: {str(e)}', 500)


@app.route('/api/leads', methods=['POST'])
# ⚠️ `owner` مكتوب صراحةً حتى لو `ROLE_ALIASES` بيورّثه `admin`.
# الوراثة سهل تتغيّر، والنتيجة ساعتها بتبقى «الأونر مش عارف يضيف
# ليد» من غير أي رسالة تقول ليه. و`telesales` بيورث `sales_agent`.
@check_role(['admin', 'manager', 'sales_agent', 'owner'])
@audit_log('lead_create', target_type='lead')
def create_lead():
    """إنشاء ليد جديد يدوي (مع ربط بإعلان اختياري)"""
    try:
        body = request.get_json()
        phone = (body.get('phone') or '').strip()
        if not phone:
            return error_response('رقم التليفون مطلوب', 400)

        import re
        phone_clean = re.sub(r'\D', '', phone)

        row = {
            'phone': phone,
            'phone_clean': phone_clean,
            'name': body.get('name') or None,
            'email': body.get('email') or None,
            'project_id': body.get('project_id') or None,
            'assigned_to': ((body.get('assigned_to') or request.user_id) if (db.table('employees').select('role').eq('id', request.user_id).single().execute().data or {}).get('role') in ('admin', 'manager', 'owner') else request.user_id),
            'source': body.get('source') or 'manual',
            # ⚠️ `created_by` غير `assigned_to`. التاني بيتغيّر مع كل
            # تحويل — المندوب يضيف ليد، المدير يحوّله لزميله، وبعد
            # شهر محدش يعرف مين اللي جابه. ومع العمولات ده بيبقى
            # خلاف. الأول بيتكتب مرة واحدة ومابيتغيّرش.
            'created_by': request.user_id,
            # ⚠️ من غير السطر ده الليد الجديد بيوصل الموظف بـ`assigned_at`
            # فاضية، وترتيب قايمته (الأحدث وصولاً فوق) بيرجّعه لمكانه
            # حسب `created_at` بس. يعني المندوب يضيف ليد ومايلقهوش فوق.
            'assigned_at': datetime.utcnow().isoformat(),
            'quality': body.get('quality', 'unknown'),
            'ad_campaign_id': body.get('ad_campaign_id') or None,
            'developer': body.get('developer') or None,
            'offplan_project_id': body.get('offplan_project_id') or None,
            'utm_source': body.get('utm_source') or None,
            'utm_medium': body.get('utm_medium') or None,
            'utm_campaign': body.get('utm_campaign') or None,
            'developer': body.get('developer') or None,
        }
        # ⚠️ المسار ده كان بيعمل `insert` على طول من غير أي فحص —
        # و`manual` طلع طرف في كل حالة تكرار تقريباً في القاعدة.
        # الرقم الموجود دلوقتي بيتحدّث بدل ما يتكرر، و**مابيتسرقش**
        # من المندوب اللي شايله (`assigned_to` محمي في lead_upsert).
        new_lead, was_created = upsert_lead(db, row)
        if not new_lead:
            return error_response('تعذّر إنشاء الليد', 500)

        if was_created:
            if new_lead.get('assigned_to'):
                notify_lead_assigned(new_lead['assigned_to'], new_lead.get('name'),
                                     new_lead.get('phone'), new_lead.get('id'))
            # التقييم بيحتاج `id`. لو الإدخال رجع من غيره، الليد
            # اتعمل فعلاً — فمانفشّلش الطلب عشان خطوة إضافية.
            if new_lead.get('id'):
                threading.Thread(target=score_lead_ml, args=(new_lead['id'],),
                                 daemon=True).start()
            return success_response(new_lead, 'تم إنشاء الليد ✅', 201)

        # الرقم موجود — بنقول لمين عشان اللي بيضيف ميفضلش يحاول
        owner = ''
        if new_lead.get('assigned_to'):
            with contextlib.suppress(Exception):
                e = db.table('employees').select('full_name').eq(
                    'id', new_lead['assigned_to']).single().execute()
                if e.data:
                    owner = f" — عند {e.data.get('full_name')}"
        return success_response(new_lead, f'الرقم ده موجود عندنا خلاص{owner} ✅ حدّثنا الناقص', 200)
    except Exception as e:
        return error_response(f"Lead Create Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>/contact', methods=['GET'])
@require_auth
@rate_limit('lead_contact_reveal', max_per_min=20)
def reveal_lead_contact(lead_id):
    """رقم وإيميل ليد **واحد** — للضغط على زرار مكالمة أو واتساب.

    ⚠️ ده الباب الوحيد اللي بيخرج منه رقم عميل لغير المالك بعد
    إخفاء القوايم. عشان كده:
      • ليد واحد في الطلب — مفيش تصدير بالجملة من هنا
      • بيعدّي على نفس فحص ملكية الليد بتاع باقي المسارات
      • كل كشف بيتسجّل في `admin_audit_log` باسم اللي فتحه
      • سقف ٢٠ في الدقيقة — الشغل الطبيعي تحته بكتير
    """
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        row = db.table('leads').select('id, name, phone, email').eq(
            'id', lead_id).single().execute().data
    except Exception:
        row = None
    if not row:
        return error_response('الليد غير موجود', 404)

    with quiet('تسجيل كشف رقم عميل'):
        db.table('admin_audit_log').insert({
            'admin_id': request.user_id, 'action': 'lead_contact_revealed',
            'target_type': 'lead', 'target_id': lead_id,
            'details': {'name': row.get('name')},
        }).execute()

    return success_response({'phone': row.get('phone'), 'email': row.get('email')})


@app.route('/api/leads/<lead_id>', methods=['PATCH'])
@require_auth
@audit_log('lead_update', target_type='lead')
def admin_update_lead(lead_id):
    """تحديث بيانات ليد (أدمن/مانيجر/إيجنت)."""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        body = request.get_json() or {}
        allowed = [
            'name', 'phone', 'email', 'source', 'status', 'assigned_to',
            'budget', 'preferred_location', 'property_type', 'notes', 'developer', 'utm_campaign', 'offplan_project_id'
        ]
        updates = {k: body[k] for k in allowed if k in body}
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)

        # ── إعادة التعيين: للأدمن والمانيجر بس ──
        #
        # من غير الفحص ده الموظف يبعت {"assigned_to": "<id بتاعه>"} على
        # ليد شريكه وياخده — والعمولة والـXP معاه. التحويل بين الموظفين
        # ليه مسار خاص (/api/leads/<id>/transfer) فيه سجل وموافقة.
        #
        # ⚠️ **بس الفحص لازم يبقى على «هل اتغيّر فعلاً؟» مش على «هل
        # المفتاح موجود في الطلب؟».** الفرق ده كان بق حقيقي كلّف مندوب
        # أسبوعين:
        #
        #   فورم تعديل الليد بيبعت `assigned_to` **دايمًا**. والمندوب
        #   مالوش صلاحية على /api/admin/employees، فالقايمة بتفضل
        #   فاضية والقيمة بتخرج `null`. يعني كل مرة المندوب يعدّل
        #   **اسم** ليد، الطلب بيحمل `assigned_to: null` — والفحص
        #   القديم كان بيرد 403 «إعادة التعيين للأدمن أو المانيجر».
        #
        #   المندوب شايف إنه بيغيّر اسم، والرسالة بتكلّمه عن تعيين
        #   مالهوش أي علاقة بيه. اتبلّغت على إنها «رسالة غريبة بتقول
        #   للأدمن» — ومحدش ربطها بالتعديل.
        #
        # وكمان: `null` هنا معناها «شيل الليد من صاحبه». حتى لو الفحص
        # سمح، المندوب كان هيفقد الليد وهو بيصلّح حرف في الاسم.
        if 'assigned_to' in updates:
            _new_owner = updates.get('assigned_to')
            _cur_owner = None
            with quiet():
                _c = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
                _cur_owner = (_c.data or {}).get('assigned_to')
            # قيمة فاضية أو نفس الموظف = مش إعادة تعيين. بنشيلها من
            # التحديث خالص بدل ما نرفض الطلب كله.
            if not _new_owner or _new_owner == _cur_owner:
                updates.pop('assigned_to', None)
            elif _my_role() not in ('admin', 'manager', 'owner'):
                return error_response(
                    'إعادة تعيين الليد للأدمن أو المانيجر — استخدم طلب التحويل', 403)
            if not updates:
                return error_response('لا توجد بيانات للتحديث', 400)

        if 'phone' in updates and updates['phone']:
            import re
            updates['phone_clean'] = re.sub(r'\D', '', updates['phone'])

        # هل الموظف المسؤول بيتغير؟ (عشان نرنّ عليه بعد الحفظ)
        newly_assigned = None
        if updates.get('assigned_to'):
            with quiet():
                cur = db.table('leads').select('assigned_to').eq('id', lead_id).single().execute()
                if (cur.data or {}).get('assigned_to') != updates['assigned_to']:
                    newly_assigned = updates['assigned_to']

        result = db.table('leads').update(updates).eq('id', lead_id).execute()
        if not result.data:
            return error_response('الليد غير موجود', 404)

        # 🔔 رنّ على الموظف الجديد لو التعيين اتغير
        if newly_assigned:
            row = result.data[0]
            notify_lead_assigned(newly_assigned, row.get('name'), row.get('phone'), lead_id)

        # سجّل في تايم لاين الليد مين اللي عدّل وإيه اللي اتغيّر (يظهر في "السجل")
        try:
            editor = db.table('employees').select('full_name').eq(
                'id', request.user_id).single().execute()
            editor_name = (editor.data or {}).get('full_name') or 'موظف'
            _field_ar = {'name': 'الاسم', 'phone': 'الموبايل', 'email': 'الإيميل',
                         'source': 'المصدر', 'status': 'الحالة', 'assigned_to': 'الموظف المسؤول',
                         'budget': 'الميزانية', 'preferred_location': 'المنطقة',
                         'property_type': 'نوع العقار', 'notes': 'الملاحظات'}
            changed_ar = [_field_ar.get(k, k) for k in updates if k != 'phone_clean']
            db.table('actions_log').insert({
                'employee_id': request.user_id,
                'lead_id':     lead_id,
                'action':      'lead_updated',
                'xp_earned':   0,
                'coins_earned': 0,
                'details':     {'by': editor_name,
                                'fields': changed_ar,
                                'summary': '✏️ {} عدّل: {}'.format(editor_name, '، '.join(changed_ar))},
                'ref_type':    'lead_update',
            }).execute()
        except Exception:
            logger.debug('عطل مكتوم في app.py:1356', exc_info=True)

        # Trigger ML scoring in background thread
        threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()

        return success_response(result.data[0], 'تم تحديث بيانات الليد ✅')
    except Exception as e:
        return error_response(f"Lead Update Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('lead_delete', target_type='lead')
def admin_delete_lead(lead_id):
    """حذف ليد فردي وسجلاته المرتبطة."""
    try:
        # Delete related data first
        related = ['lead_status_history', 'whatsapp_messages', 'lead_notes', 'actions_log', 'activity_feed']
        for tbl in related:
            with quiet():
                db.table(tbl).delete().eq('lead_id', lead_id).execute()

        db.table('leads').delete().eq('id', lead_id).execute()
        return success_response(None, 'تم حذف الليد بنجاح')
    except Exception as e:
        return error_response(f"Lead Delete Error: {str(e)}", 500)


@app.route('/api/leads/delete-multiple', methods=['POST'])
@rate_limit('leads_bulk_delete', max_per_min=10)
@check_role(['admin', 'manager'])
@audit_log('leads_bulk_delete', target_type='lead')
def admin_delete_multiple_leads():
    """حذف جماعي لليدز."""
    try:
        body = request.get_json() or {}
        lead_ids = body.get('ids', [])
        if not lead_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # Delete related first
        related = ['lead_status_history', 'whatsapp_messages', 'lead_notes', 'actions_log', 'activity_feed']
        for tbl in related:
            with quiet():
                db.table(tbl).delete().in_('lead_id', lead_ids).execute()

        db.table('leads').delete().in_('id', lead_ids).execute()
        return success_response(None, f'تم حذف {len(lead_ids)} من الليدز بنجاح')
    except Exception as e:
        return error_response(f"Leads Bulk Delete Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>/link-ad', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('lead_link_ad', target_type='lead')
def link_lead_to_ad(lead_id):
    """ربط ليد بإعلان أو فك الارتباط"""
    try:
        body = request.get_json()
        updates = {
            'ad_campaign_id': body.get('ad_campaign_id') or None,
        }
        if 'utm_source' in body:
            updates['utm_source'] = body['utm_source'] or None
        if 'utm_medium' in body:
            updates['utm_medium'] = body['utm_medium'] or None
        if 'utm_campaign' in body:
            updates['utm_campaign'] = body['utm_campaign'] or None

        result = db.table('leads').update(updates).eq('id', lead_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم ربط الليد بالإعلان ✅')
    except Exception as e:
        return error_response(f"Link Ad Error: {str(e)}", 500)


@app.route('/api/leads/import', methods=['POST'])
@rate_limit('leads_import', max_per_min=6)
@check_role(['admin', 'manager'])
@audit_log('leads_import')
def import_leads_excel():
    """استيراد ليدز من Excel — كل الشيتات، كشف عمود الأرقام تلقائياً، تنظيف float/سلاش/نقطة، استثناء الملّاك/الموظفين."""
    import openpyxl
    from datetime import datetime as _dt, date as _date

    f = request.files.get('file')
    if not f or not f.filename.endswith(('.xlsx', '.xls')):
        return error_response('يرجى رفع ملف Excel (.xlsx)', 400)

    PHONE_ALIASES = {'phone','phone number','phone no','phonenumber','mobile','mobile number','mobile no',
        'number','numbers','contact','contact number','whatsapp','whatsapp number','tel','telephone',
        'الموبايل','رقم الموبايل','الهاتف','رقم الهاتف','رقم','الرقم','تليفون','التليفون','موبايل','الأرقام','الارقام','واتساب','الواتساب'}
    NAME_ALIASES = {'name','client name','lead name','full name','clientname','client','الاسم','اسم العميل','اسم','العميل'}
    EMAIL_ALIASES = {'email','email address','mail','الإيميل','الايميل','البريد'}
    NOTE_ALIASES = {'notes','comments','comment','description','ملاحظات','الملاحظات','تعليق'}
    SOURCE_ALIASES = {'source','lead source','المصدر'}
    LOCATION_ALIASES = {'location','city','المدينة','الموقع','المنطقة'}
    DEVELOPER_ALIASES = {'developer','المطور','المطوّر','مطور','developer name','المطوِّر','project','مشروع','المشروع','project name','بروجكت'}
    CAMPAIGN_ALIASES = {'campaign','الحملة','الحمله','الاعلان','الإعلان','ad','ad name','adname','campaign name','utm_campaign','utm','الكامبين','كامبين','اعلان'}
    STATUS_ALIASES = {'status','lead status','stage','الحالة','الحاله','حالة','حالة العميل','المرحلة','المرحله','الاستاتوس'}
    SKIP_SHEET = re.compile(r'owner|employee|staff|dashboard|ملّ?اك|موظف|مالك|إحصائ|stats', re.I)

    status_map = {'جديد':'new','new':'new','اتواصل':'contacted','contacted':'contacted','تم التواصل':'contacted',
        'مهتم':'interested','interested':'interested',
        'لم يرد':'no_answer','لم يرد على المكالمة':'no_answer','no answer':'no_answer','no_answer':'no_answer','مردش':'no_answer',
        'غير مهتم':'rejected','rejected':'rejected','not interested':'rejected',
        'ميتنج':'meeting_set','meeting_set':'meeting_set','meeting':'meeting_set','اجتماع':'meeting_set','اجتماع محدد':'meeting_set','موعد محدد':'meeting_set',
        'تفاوض':'negotiation','negotiation':'negotiation',
        'فاز':'closed_won','closed_won':'closed_won','won':'closed_won','تم البيع':'closed_won','مكسوب':'closed_won',
        'خسارة':'closed_lost','closed_lost':'closed_lost','lost':'closed_lost','خساره':'closed_lost'}

    def _norm(h):
        return re.sub(r'\s+', ' ', str(h).strip().lower()) if h is not None else ''

    _ar_digits = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
    default_cc = (request.form.get('default_country') or '971').strip()
    def _add_cc(d):
        if not d:
            return ''
        if d.startswith('00'):
            d = d[2:]
        # إماراتي محلي بدون كود
        if len(d) == 10 and d.startswith('05'):
            return '971' + d[1:]
        if len(d) == 9 and d.startswith('5'):
            return '971' + d
        # مصري محلي بدون كود
        if len(d) == 11 and d.startswith('01'):
            return '20' + d[1:]
        # أي رقم تاني نسيبه زي ما هو (معاه كوده بالفعل)
        return d
    #  ⚠️ الحد الأدنى كان **٨** خانات قبل إضافة كود البلد، فالاستيراد كان
    #  بيقبل قمامة في صمت. النتيجة في الداتا: ١٨ ليد بأرقام مستحيل
    #  الاتصال بيها — ٩ منهم من ٨ خانات ببادئات موبايل إماراتي
    #  (`50383673`, `55562820`, …) يعني **خانة ناقصة**، و٩ من ٩ خانات
    #  بتبدأ ٣/٤/٦ (`605667378`, `396043585`, …) والإماراتي بيبدأ ٥ دايماً.
    #
    #  الرقم الناقص خانة **مش مشوّه — ضايع**. مفيش طريقة تعرف الخانة إيه
    #  ولا مكانها، فالصح إن الاستيراد يرفضه ويقوله في تقرير الأخطاء بدل
    #  ما يدخّله ويخلّي مندوب يضيّع وقته عليه بعد شهور.
    #
    #  الحد بقى **١٠ خانات بعد** إضافة كود البلد — أقصر رقم دولي معقول.
    MIN_PHONE_DIGITS = 10

    def _valid_phone(d):
        return bool(d) and d.isdigit() and MIN_PHONE_DIGITS <= len(d) <= 15

    def _digits_of(v):
        if v is None or isinstance(v, (_dt, _date)):
            return ''
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return re.sub(r'\D', '', str(v).translate(_ar_digits))

    def _to_phone(v):
        if v is None or isinstance(v, (_dt, _date)):
            return ''
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        s = str(v).translate(_ar_digits)
        # الفحص بيتم على الرقم **بعد** إضافة كود البلد، مش قبلها — لأن
        # `_add_cc` هو اللي بيحوّل `501234567` لـ`971501234567`.
        for p in re.split(r'[\/,|؛;\n]+', s):
            d = _add_cc(re.sub(r'\D', '', p))
            if _valid_phone(d):
                return d
        d = _add_cc(re.sub(r'\D', '', s))
        return d if _valid_phone(d) else ''

    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
    except Exception as e:
        return error_response(f'تعذّر فتح الملف: {str(e)}', 400)

    created = 0; skipped = 0; duplicates = 0; updated = 0; bad_phones = 0; errors = []; sheets_report = []; seen_phones = set()
    total_sheets = len(wb.sheetnames)

    for sheet_name in wb.sheetnames:
        if SKIP_SHEET.search(sheet_name or ''):
            sheets_report.append(f'{sheet_name}: تم تخطيه (مش ليدز)'); continue
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows) < 2:
            continue
        headers = [_norm(h) for h in rows[0]]
        col_map = {}
        for i, h in enumerate(headers):
            if h in PHONE_ALIASES and 'phone' not in col_map.values(): col_map[i] = 'phone'
            elif h in NAME_ALIASES and 'name' not in col_map.values(): col_map[i] = 'name'
            elif h in EMAIL_ALIASES and 'email' not in col_map.values(): col_map[i] = 'email'
            elif h in NOTE_ALIASES and 'notes' not in col_map.values(): col_map[i] = 'notes'
            elif h in SOURCE_ALIASES and 'source' not in col_map.values(): col_map[i] = 'source'
            elif h in LOCATION_ALIASES and 'city' not in col_map.values(): col_map[i] = 'city'
            elif h in DEVELOPER_ALIASES and 'developer' not in col_map.values(): col_map[i] = 'developer'
            elif h in CAMPAIGN_ALIASES and 'campaign' not in col_map.values(): col_map[i] = 'campaign'
            elif h in STATUS_ALIASES and 'status' not in col_map.values(): col_map[i] = 'status'
        if 'phone' not in col_map.values():
            ncols = max((len(r) for r in rows), default=0)
            best_col, best_hits = None, 0
            for c in range(ncols):
                if c in col_map: continue
                hits = sum(1 for r in rows[1:] if c < len(r) and _to_phone(r[c]))
                if hits > best_hits: best_hits, best_col = hits, c
            if best_col is not None and best_hits >= max(3, 0.2 * (len(rows) - 1)):
                col_map[best_col] = 'phone'
        if 'phone' not in col_map.values() and 'name' not in col_map.values():
            sheets_report.append(f'{sheet_name}: مفيش عمود أرقام/أسماء'); continue

        sheet_created = 0
        for row_idx, row in enumerate(rows[1:], start=2):
            parsed = {}
            for col_idx, field in col_map.items():
                val = row[col_idx] if col_idx < len(row) else None
                if val is not None: parsed[field] = val
            phone_raw = parsed.get('phone')
            phone_clean = _to_phone(phone_raw)
            name = str(parsed.get('name')).strip() if parsed.get('name') is not None else ''
            # فيه رقم مكتوب في الشيت لكنه مارضيش يعدّي الفحص.
            #
            # مابنرفضش الصف لو فيه اسم — ده قرار موجود ومختبَر
            # (`test_too_short_phone_rejected`): الليد بيتقبل بالاسم بس.
            # اللي بنضيفه إن الرقم المكسور **يتقال** ويتعلّم بدل ما يعدّي
            # في صمت ويقعد في الأرشيف لحد ما حد يكتشفه بعد شهور.
            _raw_digits = _digits_of(phone_raw)
            _bad_phone = bool(_raw_digits) and not phone_clean
            if _bad_phone:
                bad_phones += 1
                if len(errors) < 10:
                    errors.append(f'{sheet_name} صف {row_idx}: رقم غير صالح ({_raw_digits})')
            if not phone_clean and not name:
                skipped += 1; continue
            if phone_clean and phone_clean in seen_phones:
                duplicates += 1; continue
            _dev = (str(parsed.get('developer')).strip() if parsed.get('developer') else None)
            _src = (str(parsed.get('source')).strip() if parsed.get('source') else None)
            _loc = (str(parsed.get('city')).strip() if parsed.get('city') else None)
            if phone_clean:
                try:
                    ex = db.table('leads').select('id').eq('phone_clean', phone_clean).limit(1).execute()
                    if ex.data:
                        _upd = {}
                        if _dev: _upd['developer'] = _dev
                        if _src and _src != 'excel_import': _upd['source'] = _src
                        if _loc: _upd['preferred_location'] = _loc
                        if _upd:
                            with quiet():
                                db.table('leads').update(_upd).eq('id', ex.data[0]['id']).execute()
                                updated += 1
                        seen_phones.add(phone_clean); duplicates += 1; continue
                except Exception:
                    logger.debug('عطل مكتوم في app.py:1568', exc_info=True)
            phone_display = ('+' + phone_clean) if phone_clean else (str(phone_raw).strip() if phone_raw is not None else None)
            raw_status = str(parsed.get('status', '')).strip().lower()
            lead_status = status_map.get(raw_status, 'new')
            email_val = str(parsed.get('email')).strip() if parsed.get('email') is not None else None
            if email_val and '@' not in email_val: email_val = None
            lead_row = {
                'name': name or None,
                'phone': phone_display,
                'phone_clean': phone_clean or None,
                'email': email_val,
                'source': (str(parsed.get('source')).strip() if parsed.get('source') else None) or 'excel_import',
                'status': lead_status,
                'preferred_location': (str(parsed.get('city')).strip() if parsed.get('city') else None),
                'notes': (str(parsed.get('notes')).strip() if parsed.get('notes') else None),
                'developer': (str(parsed.get('developer')).strip() if parsed.get('developer') else None),
                'utm_campaign': (str(parsed.get('campaign')).strip() if parsed.get('campaign') else None),
                'imported_from': f'excel_{f.filename}:{sheet_name}',
            }
            if _bad_phone:
                # علامة صريحة عشان محدش يضيّع وقته، والرقم الأصلي محفوظ
                # في الملاحظة للمراجعة من الملف المصدر.
                lead_row['quality'] = 'invalid_phone'
                _n = (lead_row.get('notes') or '').strip()
                lead_row['notes'] = ((_n + '\n') if _n else '') + \
                    f'⚠️ الرقم في الملف غير صالح ({_raw_digits} — {len(_raw_digits)} خانة). محتاج مراجعة.'
            lead_row = {k: v for k, v in lead_row.items() if v is not None}
            try:
                # الفحص اللي فوق بيقع في `except` بيسجّل على `debug`
                # ويكمّل للإضافة — فلو الاستعلام وقع، النسخة بتتعمل
                # بصمت. `upsert_lead` بيفحص تاني وبيسجّل بصوت عالي.
                _lead, _new = upsert_lead(db, lead_row)
                if _new:
                    created += 1; sheet_created += 1
                else:
                    duplicates += 1
                if phone_clean: seen_phones.add(phone_clean)
            except Exception as e:
                if len(errors) < 10: errors.append(f'{sheet_name} صف {row_idx}: {str(e)[:80]}')
        sheets_report.append(f'{sheet_name}: {sheet_created} ليد')

    wb.close()
    msg = f'تم استيراد {created} ليد من {total_sheets} شيت'
    if updated: msg += f'، حُدّث {updated}'
    if duplicates: msg += f'، {duplicates} مكرر'
    if skipped: msg += f'، {skipped} صف فاضي'
    if bad_phones: msg += f'، {bad_phones} رقم غير صالح (اترفض)'
    if errors: msg += f'، {len(errors)} خطأ'
    return success_response({'created': created, 'updated': updated, 'duplicates': duplicates, 'skipped': skipped,
                             'bad_phones': bad_phones, 'errors': errors[:10], 'sheets': sheets_report}, msg)


@app.route('/api/leads/template')
@require_auth
def leads_template():
    """تحميل نموذج Excel لاستيراد الليدز"""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'الليدز'
    ws.sheet_view.rightToLeft = True

    headers = ['الاسم', 'الموبايل', 'الإيميل', 'المصدر', 'الحالة', 'الجودة', 'الميزانية', 'المدينة', 'البلد', 'ملاحظات']
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='3B82F6', end_color='3B82F6', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border

    sample = [
        ['أحمد محمد', '0501234567', 'ahmed@email.com', 'Facebook', 'جديد', 'warm', '500K-1M', 'دبي', 'الإمارات', 'مهتم بفيلا'],
        ['سارة علي', '0559876543', 'sara@email.com', 'Instagram', 'مهتم', 'hot', '1M-2M', 'أبوظبي', 'الإمارات', ''],
    ]
    for r, data in enumerate(sample, 2):
        for c, val in enumerate(data, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal='center')

    for col in range(1, len(headers) + 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 18

    # تعليمات
    ws2 = wb.create_sheet('تعليمات')
    ws2.sheet_view.rightToLeft = True
    instructions = [
        'تعليمات استيراد الليدز:',
        '',
        '1. عمود "الاسم" أو "الموبايل" مطلوب على الأقل',
        '2. الحالة: جديد، اتواصل، مهتم، ميتنج، تفاوض، فاز، خسارة',
        '3. الجودة: hot, warm, cold, unknown',
        '4. الأرقام المكررة يتم تخطيها تلقائياً',
        '5. المصدر: Facebook, Instagram, Google, WhatsApp, Website, referral, أو أي نص',
    ]
    for r, txt in enumerate(instructions, 1):
        ws2.cell(row=r, column=1, value=txt).font = Font(size=12)
    ws2.column_dimensions['A'].width = 60

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, download_name='leads_template.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.route('/api/leads/assign-range', methods=['POST'])
@rate_limit('leads_assign_range', max_per_min=10)
@check_role(['admin', 'manager'])
@audit_log('leads_assign_range', target_type='lead')
def assign_leads_range():
    """توزيع يدوي: يخصّص الليدز من النطاق [start..end] (بترتيب الأحدث=1) لموظف معيّن."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    project_id = data.get('project_id') or None
    try:
        start = int(data.get('start'))
        end = int(data.get('end'))
    except (TypeError, ValueError):
        return error_response('حدد بداية ونهاية النطاق بأرقام صحيحة', 400)
    if not employee_id:
        return error_response('اختر الموظف', 400)
    if start < 1 or end < start:
        return error_response('النطاق غير صحيح', 400)
    try:
        q = db.table('leads').select('id')
        if project_id:
            q = q.eq('project_id', project_id)
        rows = q.order('created_at', desc=True).limit(end).execute().data or []
        ids = [r['id'] for r in rows[start - 1:end]]
        if not ids:
            return error_response('مفيش ليدز في النطاق ده', 404)
        assigned = 0
        now_iso = datetime.utcnow().isoformat()
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            db.table('leads').update({'assigned_to': employee_id, 'assigned_at': now_iso}).in_('id', chunk).execute()
            assigned += len(chunk)
        with quiet():
            notify_lead_assigned(employee_id, f'{assigned} ليد', None, None)
        return success_response({'assigned': assigned, 'from': start, 'to': end},
                                f'تم تخصيص {assigned} ليد للموظف')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/leads/my-transfer', methods=['POST'])
@require_auth
#  ⚠️ الراوت ده كان **من غير أي تسجيل تدقيق**، وهو أخطر عملية على
#  الليدز في النظام كله: بيشيل التعيين عن ليدز بالجملة، والأدمن يقدر
#  ينفّذه على ليدز أي حد.
#
#  الأثر الحقيقي: لما ٦٩٣ ليد فقدوا تعيينهم، البحث في
#  `admin_audit_log` رجع نضيف تماماً — لأن المسار اللي غالباً عمل
#  الحركة مكانش بيسجّل. عملية بالجملة من غير أثر معناها إنك مش
#  هتعرف مين عملها ولا امتى، وده اللي عطّل التشخيص.
@audit_log('leads_transfer')
def my_transfer_leads():
    """الموظف يحوّل ليدزه لزميل أو يرجّعها للمخزن. الأدمن/المانيجر على أي ليدز."""
    data = request.json or {}
    lead_ids = data.get('lead_ids') or []
    target = data.get('target') or None
    if not lead_ids:
        return error_response('محدّدش أي ليد', 400)
    try:
        _e = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = (_e.data or {}).get('role') in ('admin', 'manager', 'owner')
    except Exception:
        is_admin = False
    rows = db.table('leads').select('id, assigned_to, name, phone').in_('id', lead_ids).execute().data or []
    if not rows:
        return error_response('الليدز مش موجودة', 404)
    if not is_admin:
        for r in rows:
            if r.get('assigned_to') != request.user_id:
                return error_response('تقدر تحوّل ليدزك إنت بس', 403)
    ids = [r['id'] for r in rows]
    now_iso = datetime.utcnow().isoformat()
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        db.table('leads').update({'assigned_to': target, 'assigned_at': (now_iso if target else None)}).in_('id', chunk).execute()
    if target:
        with quiet():
            notify_lead_assigned(target, f'{len(ids)} ليد', None, None)
        return success_response({'count': len(ids)}, f'تم تحويل {len(ids)} ليد')
    return success_response({'count': len(ids)}, f'تم إرجاع {len(ids)} ليد للمخزن')


@app.route('/api/leads/return', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('lead_return', target_type='lead')
def return_leads():
    """إرجاع ليدز للسيستم (إلغاء التخصيص) + تسجيل كل مرة إرجاع بالتاريخ + إشعار الموظف."""
    data = request.json or {}
    lead_ids = data.get('lead_ids') or []
    employee_id = data.get('employee_id')
    reason = (data.get('reason') or '').strip() or None
    try:
        # لو مفيش ليدز محددة بس فيه موظف => رجّع كل ليدزه
        if not lead_ids and employee_id:
            rows = db.table('leads').select('id, assigned_to').eq('assigned_to', employee_id).execute().data or []
        else:
            rows = db.table('leads').select('id, assigned_to').in_('id', lead_ids).execute().data or []
        rows = [r for r in rows if r.get('assigned_to')]
        if not rows:
            return error_response('مفيش ليدز مخصّصة للإرجاع', 404)

        now_iso = datetime.utcnow().isoformat()
        log_rows, ids, affected = [], [], {}
        for r in rows:
            prev = r.get('assigned_to')
            ids.append(r['id'])
            affected[prev] = affected.get(prev, 0) + 1
            log_rows.append({
                'lead_id': r['id'], 'employee_id': prev,
                'returned_by': request.user_id, 'reason': reason, 'returned_at': now_iso,
                # noqa: E501 — `released_by` كان بيفضل فاضي دايماً، فمافيش مساءلة على الإرجاع الجماعي
            })
        # إلغاء التخصيص دفعات
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            db.table('leads').update({
                'assigned_to': None, 'assigned_at': None,
                'released_at': now_iso, 'released_by': request.user_id,
            }).in_('id', chunk).execute()
        # تسجيل السجل
        with quiet():
            db.table('lead_return_log').insert(log_rows).execute()
        # إشعار كل موظف اترجعت ليدزه + كام مرة اترجع إجمالاً
        for emp_id, cnt in affected.items():
            total_ret = cnt
            with quiet():
                rc = db.table('lead_return_log').select('id', count='exact').eq('employee_id', emp_id).execute()
                total_ret = rc.count or cnt
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': emp_id, 'event_type': 'lead_returned',
                    'title': f'↩️ اترجع منك {cnt} ليد للسيستم',
                    'message': f'إجمالي مرات الإرجاع: {total_ret}' + (f' · السبب: {reason}' if reason else ''),
                    'icon': '↩️', 'is_public': False, 'metadata': {'count': cnt, 'total_returns': total_ret},
                }).execute()
            with quiet():
                send_push_to_employee(emp_id, '↩️ اترجعت ليدز', f'اترجع منك {cnt} ليد (إجمالي مرات الإرجاع: {total_ret})')

        return success_response(
            {'returned': len(ids), 'affected': affected},
            f'تم إرجاع {len(ids)} ليد للسيستم ✅')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/employees/<employee_id>/return-leads', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('return_employee_leads', target_type='employee')
def return_employee_leads(employee_id):
    """إرجاع كل ليدز موظف للمخزن (إلغاء الإسناد assigned_to=NULL)."""
    try:
        updated = db.table('leads').update({
            'assigned_to': None,
            'updated_at':  datetime.utcnow().isoformat(),
        }).eq('assigned_to', employee_id).execute()
        count = len(updated.data or [])
        return success_response({'returned': count}, f'تم إرجاع {count} ليد')
    except Exception as e:
        return error_response(f"Return Leads Error: {str(e)}", 500)


@app.route('/api/leads/bulk-assign', methods=['POST'])
@check_role(['admin'])
@rate_limit('bulk_assign', max_per_min=10)
@audit_log('bulk_assign', target_type='lead')
def bulk_assign_leads():
    """
    توزيع الليدز بسرعة الصاروخ باستخدام Database-side logic (RPC).
    هنا بنستخدم الـ Stored Procedure اللي عملناه في Postgres.
    """
    try:
        data = request.json or {}
        project_id = data.get('project_id')
        limit = int(data.get('limit', 1000))  # الافتراضي توزيع 1000 ليد

        # ── سقف الليدز المفتوحة ──
        # من غير الحد ده، توزيعة واحدة بتحطّ ألف ليد على تسع موظفين
        # (١١١ للواحد فوق اللي معاهم أصلاً) والنتيجة كومة محدش بيفتحها.
        #
        # بنحسب الطاقة المتاحة الفعلية = مجموع (السقف − المفتوح حاليًا)
        # لكل مندوب نشط، وبنقصّ الـlimit عليها.
        #
        # ⚠️ تقريب مش ضمان: الـRPC بيوزّع بالتساوي (round-robin) ومابيبصّش
        # على حمل كل واحد، فالمندوب المحمّل ممكن يعدّي سقفه شوية. الحد
        # ده بيمنع الإغراق الجماعي، مش بيضبط كل حالة على حدة. الضبط
        # الدقيق محتاج تعديل الـRPC نفسه.
        if not data.get('override_cap'):
            try:
                agents = db.table('employees').select('id').eq(
                    'role', 'sales_agent').eq('is_active', True).execute().data or []
            except Exception:
                agents = []
            if agents:
                counts = [_open_leads_count(a['id']) for a in agents]
                if any(c < 0 for c in counts):
                    return error_response('تعذّر حساب أحمال المندوبين — حاول تاني', 503)
                capacity = sum(max(LEAD_OPEN_CAP - c, 0) for c in counts)
                if capacity <= 0:
                    return error_response(
                        f'كل المندوبين واصلين السقف ({LEAD_OPEN_CAP} ليد مفتوح). '
                        f'استنى لما يقفلوا اللي معاهم، أو ابعت override_cap=true '
                        f'لو التوزيع ده مقصود.', 409)
                if limit > capacity:
                    limit = capacity

        # ⚠️ في وضع المراقبة التوزيع التلقائي متوقّف. المسار ده بيتنده
        # من زرار الأدمن ومن صائب — والاتنين لازم يقفوا، وإلا «إيقاف
        # الوكيل» بيبقى كلام على الشاشة بس.
        if agent_is_observing():
            return agent_paused_response()

        # تنفيذ التوزيع بطلب واحد فقط لقاعدة البيانات
        result = db.rpc('distribute_leads_to_agents', {
            'p_project_id': project_id,
            'p_limit': limit
        }).execute()

        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)

        return success_response(result.data, "Bulk distribution completed successfully")
    except Exception as e:
        return error_response(f"Bulk Assignment Error: {str(e)}", 500)


def score_lead_ml(lead_id):
    """Calculates and updates lead score using trained Machine Learning Logistic Regression."""
    try:
        # Fetch lead
        lead_res = db.table('leads').select('*').eq('id', lead_id).single().execute()
        lead = lead_res.data
        if not lead:
            return None
        if isinstance(lead, list):
            if len(lead) == 0:
                return None
            lead = lead[0]

        # Fetch messages for counts
        msg_res = db.table('whatsapp_messages').select('direction').eq('lead_id', lead_id).execute()
        msgs = msg_res.data or []
        inbound = sum(1 for m in msgs if m.get('direction') == 'inbound')
        outbound = sum(1 for m in msgs if m.get('direction') == 'outbound')

        # Load model weights from store_items
        weights_res = db.table('store_items').select('effect').eq('item_type', 'system_config').eq('name', 'ml_model_weights').execute()
        if weights_res.data and weights_res.data[0].get('effect'):
            model_data = weights_res.data[0]['effect']
            classifier = ml_scoring.LogisticRegressionClassifier.from_json(model_data)
        else:
            # Fallback if no weights have been trained yet
            classifier = ml_scoring.LogisticRegressionClassifier()

        features = ml_scoring.extract_features(lead, inbound, outbound)
        prob = classifier.predict_probability(features)
        score = int(prob * 100)

        # Update lead score in database
        db.table('leads').update({
            'lead_score': score,
            'score_updated_at': datetime.utcnow().isoformat()
        }).eq('id', lead_id).execute()

        return score
    except Exception as e:
        logger.error("Failed to score lead %s using ML: %s", lead_id, e)
        return None


# ==================== ML LEAD SCORING ENDPOINTS ====================

@app.route('/api/admin/ml/train', methods=['POST'])
@check_role(['admin'])
@rate_limit('ml_train', max_per_min=2)
@audit_log('ml_model_train')
def train_ml_model():
    """
    تدريب موديل الـ ML على بيانات الليدز.

    ⚠️ كان بيطلب ليدز `closed_won` أو `closed_lost` **بس**. والواقع
    (يوليو ٢٠٢٦): صفر من الاتنين. فالتدريب كان بيرجع «العدد غير كافي»
    كل مرة، والموديل فضل أوزانه أصفار — يعني `sigmoid(0) = 0.5` لكل
    ليد، وده اللي خلّى ٦١٠ ليد يتقيّموا بقيمتين مختلفتين بس.

    الحل: لو مفيش صفقات مقفولة، ندرّب على **التفاعل** بدل القفل —
    الليد اللي تحرّك من `new` (اتصل/اهتم/حجز) مقابل اللي اترفض أو
    مردّش. عندك ١٤٠ إيجابي و٨٤ سلبي، وده كفاية لـ٨ خصائص.

    والمهم: الرد بيقول **الموديل بيتوقّع إيه** بالظبط، عشان محدش
    يفهم «٨٠٪» إنها احتمال قفل وهي احتمال تفاعل.
    """
    ENGAGED = ('contacted', 'interested', 'meeting_set', 'negotiation', 'closed_won')
    NOT_ENGAGED = ('rejected', 'no_answer', 'closed_lost')
    try:
        # المحاولة الأولى: الصفقات المقفولة — أدق هدف لو متوفر
        leads_res = db.table('leads').select('*').or_(
            'status.eq.closed_won,status.eq.closed_lost').execute()
        leads = leads_res.data or []
        label_mode = 'closing'
        positive_statuses = ('closed_won',)

        won = sum(1 for ld in leads if ld.get('status') == 'closed_won')
        lost = len(leads) - won
        # محتاجين الفئتين موجودتين — تدريب على فئة واحدة بلا معنى
        if len(leads) < 4 or won == 0 or lost == 0:
            leads_res = db.table('leads').select('*').in_(
                'status', list(ENGAGED) + list(NOT_ENGAGED)
            ).limit(5000).execute()
            leads = leads_res.data or []
            label_mode = 'engagement'
            positive_statuses = ENGAGED
            pos = sum(1 for ld in leads if ld.get('status') in ENGAGED)
            neg = len(leads) - pos
            if pos < 10 or neg < 10:
                return error_response(
                    f'بيانات التدريب غير كافية: {pos} ليد متفاعل و{neg} غير متفاعل. '
                    f'محتاجين ١٠ من كل نوع على الأقل.', 400)

        lead_ids = [ld['id'] for ld in leads]

        # Split lead_ids into chunks of 100 to avoid query length limits
        msgs = []
        for i in range(0, len(lead_ids), 100):
            chunk = lead_ids[i:i+100]
            msg_res = db.table('whatsapp_messages').select('lead_id,direction').in_('lead_id', chunk).execute()
            if msg_res.data:
                msgs.extend(msg_res.data)

        # Count inbound/outbound per lead
        msg_counts = {}
        for m in msgs:
            lid = m['lead_id']
            dir_ = m['direction']
            if lid not in msg_counts:
                msg_counts[lid] = {'inbound': 0, 'outbound': 0}
            if dir_ == 'inbound':
                msg_counts[lid]['inbound'] += 1
            elif dir_ == 'outbound':
                msg_counts[lid]['outbound'] += 1

        X = []
        y = []
        for lead in leads:
            lid = lead['id']
            counts = msg_counts.get(lid, {'inbound': 0, 'outbound': 0})
            features = ml_scoring.extract_features(lead, counts['inbound'], counts['outbound'])
            X.append(features)
            y.append(1 if lead.get('status') in positive_statuses else 0)

        # Train model
        classifier = ml_scoring.LogisticRegressionClassifier()
        body = request.get_json(silent=True) or {}
        epochs = int(body.get('epochs', 1000))
        lr = float(body.get('lr', 0.05))

        metrics = classifier.train(X, y, epochs=epochs, lr=lr)
        if "error" in metrics:
            return error_response(metrics["error"], 400)

        model_data = classifier.to_json(metrics["means"], metrics["stds"])

        # ⚠️ الحقول اللي بتتحفظ كانت **مكتوبة بالإيد سطر سطر**.
        #
        # أول ما التدريب بقى بيرجّع `accuracy_min` و`accuracy_max`
        # و`folds`، الشاشة فضلت تعرض «٨٠.٤٪» من غير المدى — لأن
        # القيم الجديدة موصلتش للتخزين أصلاً. مفيش خطأ ومفيش
        # علامة؛ المعلومة اتحسبت ورُميت.
        #
        # القايمة بقت **استبعاد** بدل تضمين: بنحفظ كل حاجة ماعدا
        # اللي `to_json` حافظه خلاص. أي رقم جديد بيتحفظ لوحده.
        _SKIP = {"weights", "bias", "means", "stds", "feature_keys"}
        for _k, _v in metrics.items():
            if _k not in _SKIP:
                model_data[_k] = _v
        # الموديل بيتوقّع إيه بالظبط — لازم يتخزّن مع الأوزان.
        # من غيره حد يقرا "٨٠٪" ويفهمها احتمال قفل صفقة وهي احتمال
        # تفاعل. الرقم بلا تسمية أخطر من مفيش رقم.
        model_data["label_mode"] = label_mode
        model_data["predicts"] = ('احتمال إتمام الصفقة' if label_mode == 'closing'
                                  else 'احتمال تفاعل العميل (مش قفل الصفقة)')

        # Check if store_items configuration row exists
        existing = db.table('store_items').select('id').eq('item_type', 'system_config').eq('name', 'ml_model_weights').execute()
        if existing.data:
            item_id = existing.data[0]['id']
            db.table('store_items').update({
                'effect': model_data
            }).eq('id', item_id).execute()
        else:
            db.table('store_items').insert({
                'name': 'ml_model_weights',
                'item_type': 'system_config',
                'effect': model_data,
                'coin_price': 0,
                'is_available': False
            }).execute()

        metrics['label_mode'] = label_mode
        metrics['predicts'] = model_data['predicts']
        note = ('' if label_mode == 'closing' else
                ' (مفيش صفقات مقفولة كفاية — الموديل اتدرّب على التفاعل)')
        return success_response(metrics, f'تم تدريب موديل تقييم الليدز ✅{note}')
    except Exception as e:
        logger.exception("Failed to train ML model: %s", e)
        return error_response(f"Training Error: {str(e)}", 500)


@app.route('/api/admin/ml/status', methods=['GET'])
@check_role(['admin'])
def get_ml_model_status():
    """جيب حالة وإحصائيات موديل الـ ML الحالي"""
    try:
        res = db.table('store_items').select('effect').eq(
            'item_type', 'system_config').eq(
            'name', 'ml_model_weights').execute()
        if res.data and res.data[0].get('effect'):
            model_data = dict(res.data[0]['effect'])

            # ⚠️ الشاشة كانت بتقول «نشط ويعمل ✅» طول ما فيه أوزان
            # محفوظة — حتى لو الأوزان دي اتدرّبت على خصائص قديمة
            # والنظام بقى بيحسب غيرها. ساعتها كل ليد تقييمه ٥٠
            # بالظبط والشاشة مطمّنة.
            saved = model_data.get('weights') or []
            keys = model_data.get('feature_keys') or []
            stale = (len(saved) != len(ml_scoring.FEATURE_KEYS)
                     or (keys and list(keys) != ml_scoring.FEATURE_KEYS))
            model_data['is_stale'] = bool(stale)
            if stale:
                model_data['stale_reason'] = (
                    f'اتدرّب على {len(saved)} خاصية والنظام بيحسب '
                    f'{len(ml_scoring.FEATURE_KEYS)} — التقييمات دلوقتي '
                    f'مش معتمدة، اضغط «درّب الموديل»')
            model_data['current_feature_keys'] = ml_scoring.FEATURE_KEYS
            return success_response(model_data)
        else:
            return success_response({
                'trained_at': None,
                'accuracy': 0.0,
                'samples': 0,
                'feature_keys': ml_scoring.FEATURE_KEYS
            }, 'الموديل لم يدرب بعد')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/leads/<lead_id>/score-ml', methods=['POST'])
@require_auth
def score_lead_ml_endpoint(lead_id):
    """إعادة حساب تقييم الليد الحالي بـ ML وتحديثه في قاعدة البيانات"""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        score = score_lead_ml(lead_id)
        if score is None:
            return error_response('تعذر حساب التقييم لليد المحدد', 404)
        return success_response({'lead_id': lead_id, 'lead_score': score}, 'تم تحديث تقييم الليد بالـ ML')
    except Exception as e:
        return error_response(str(e), 500)


# ==================== ACTIONS ENDPOINTS ====================

@app.route('/api/actions/whatsapp', methods=['POST'])
@rate_limit('whatsapp_send', max_per_min=30)
def send_whatsapp():
    """إرسال رسالة واتساب (+ XP)"""
    data = request.json or {}
    lead_id = data.get('lead_id')
    message = data.get('message')
    template_id = data.get('template_id')

    if not lead_id:
        return jsonify({'error': 'lead_id required'}), 400

    # جيب بيانات الليد
    lead = db.table('leads').select('*').eq('id', lead_id).single().execute()
    if not lead.data:
        return jsonify({'error': 'Lead not found'}), 404

    # لو في قالب، جهز الرسالة
    if template_id:
        template = db.table('message_templates').select('*').eq(
            'id', template_id
        ).single().execute()
        if template.data:
            message = template.data['template_text']
            message = _render_template_vars(message, lead.data)

            # حدّث عداد استخدام القالب
            db.table('message_templates').update({
                'times_used': template.data['times_used'] + 1
            }).eq('id', template_id).execute()

    # 📱 إرسال فعلي عبر WhatsApp Business API
    if template_id and template.data:
        wa_resp = whatsapp_client.send_template(
            lead.data['phone_clean'],
            template.data['name'],
            language=template.data.get('language', 'ar'),
        )
    else:
        wa_resp = whatsapp_client.send_text(lead.data['phone_clean'], message or '')

    wa_status = 'sent' if wa_resp.get('ok') else ('skipped' if wa_resp.get('skipped') else 'failed')

    # سجل الرسالة
    db.table('whatsapp_messages').insert({
        'lead_id': lead_id,
        'employee_id': request.user_id,
        'direction': 'outbound',
        'message_text': message,
        'message_type': 'template' if template_id else 'text',
        'template_name': template.data['name'] if template_id and template.data else None,
        'wa_message_id': wa_resp.get('message_id'),
        'wa_status': wa_status,
    }).execute()
    _public_feed(request.user_id, 'whatsapp_sent', 'أرسل واتساب', '💬', lead_id)

    # حدّث الليد
    db.table('leads').update({
        'status': 'contacted' if lead.data['status'] == 'new' else lead.data['status'],
        'last_contact_at': datetime.utcnow().isoformat(),
        'contact_count': lead.data.get('contact_count', 0) + 1,
        'updated_at': datetime.utcnow().isoformat()
    }).eq('id', lead_id).execute()

    # 🎮 أدي XP (with Power Hour multiplier)
    xp_config = XP_CONFIG['whatsapp_sent']
    ph_mult = get_power_hour_multiplier()
    final_xp = int(xp_config['xp'] * ph_mult)
    final_coins = int(xp_config['coins'] * ph_mult)
    xp_result = db.rpc('award_xp_and_coins', {
        'p_employee_id': request.user_id,
        'p_xp': final_xp,
        'p_coins': final_coins,
        'p_reason': 'إرسال رسالة واتساب',
        'p_ref_type': 'action',
    }).execute()

    # سجل الأكشن
    db.table('actions_log').insert({
        'employee_id': request.user_id,
        'lead_id': lead_id,
        'action': 'whatsapp_sent',
        'xp_earned': final_xp,
        'coins_earned': final_coins,
        'details': {'message_preview': message[:100] if message else None}
    }).execute()

    # حدّث الإحصائيات (atomic — يمنع race condition بين request متوازيين)
    db.rpc('increment_employee_counter', {
        'p_employee_id': request.user_id,
        'p_counter':     'total_messages',
        'p_delta':       1,
    }).execute()

    # Trigger ML scoring in background thread
    threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()

    return jsonify({
        'success': True,
        'xp': xp_result.data if xp_result.data else xp_config
    })


# نتايج المكالمة المسموح بيها.
# القايمة مقفولة عن قصد: من غيرها أي نص بيتخزّن في `details`، وبعد شهر
# يبقى عندك «answered» و«رد» و«تم الرد» و«ANSWERED» كلهم لنفس الحاجة —
# ووقتها مفيش تقرير ولا موديل يقدر يعدّهم.
CALL_OUTCOMES = {
    'answered':    'ردّ',
    'no_answer':   'مردّش',
    'busy':        'مشغول',
    'voicemail':   'بريد صوتي',
    'callback':    'طلب اتصال تاني',
    'wrong_number': 'رقم غلط',
    'not_interested': 'مش مهتم',
}


@app.route('/api/actions/call', methods=['POST'])
@rate_limit('call_log', max_per_min=60)
def log_call():
    """تسجيل مكالمة (+ XP)"""
    data = request.json or {}
    lead_id = data.get('lead_id')
    duration = data.get('duration_seconds', 0)
    notes = data.get('notes')
    outcome = data.get('outcome')
    follow_up_at = data.get('follow_up_at')  # ISO date — للمتابعة

    # النتيجة **مطلوبة** ولازم تكون من القايمة.
    # كانت اختيارية وبتتقبل أي نص — والتطبيق كان بيبعت 'answered' مثبّتة
    # في الكود على كل مكالمة. يعني الجدول كان مليان نتايج مش حقيقية،
    # وده أسوأ من إنها تكون فاضية: البيانات الفاضية بتبان، والغلط بيتصدّق.
    if outcome not in CALL_OUTCOMES:
        return error_response(
            'النتيجة مطلوبة، وواحدة من: ' + '، '.join(CALL_OUTCOMES), 400)

    # 🎮 XP حسب نتيجة المكالمة (with Power Hour multiplier)
    xp_config = XP_CONFIG['call_made'].copy()
    if outcome == 'answered' and duration > 60:
        xp_config['xp'] *= 2  # مكالمة طويلة = ضعف الـ XP
    ph_mult = get_power_hour_multiplier()
    skill_mult = get_skill_xp_multiplier(request.user_id, 'call_made')
    xp_config['xp'] = int(xp_config['xp'] * ph_mult * skill_mult)
    xp_config['coins'] = int(xp_config['coins'] * ph_mult)

    try:
        # سجل الأكشن
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id': lead_id,
            'action': 'call_made',
            'xp_earned': xp_config['xp'],
            'details': {
                'duration_seconds': duration,
                'outcome': outcome,
                'outcome_label': CALL_OUTCOMES[outcome],
                'follow_up_at': follow_up_at,
                'notes': notes
            }
        }).execute()

        # أدي XP
        db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp': xp_config['xp'],
            'p_coins': xp_config['coins'],
            'p_reason': f'مكالمة - {outcome}',
            'p_ref_type': 'action',
        }).execute()

        # atomic counter bump
        db.rpc('increment_employee_counter', {
            'p_employee_id': request.user_id,
            'p_counter':     'total_calls',
            'p_delta':       1,
        }).execute()

        # موعد المتابعة — لو المندوب حدّده، يتحطّ على الليد نفسه
        # عشان الحارس يشوفه. من غير ده «كلّمني بكرة» بتضيع في ملاحظة.
        if lead_id and follow_up_at:
            with quiet():
                db.table('leads').update(
                    {'next_follow_up': follow_up_at}).eq('id', lead_id).execute()

        # Trigger ML scoring in background thread
        if lead_id:
            threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()
    except Exception as e:
        # ⚠️ كان `except Exception: pass` وبعدها `return success` —
        # يعني لو التسجيل فشل، المندوب بيشوف «اتسجّلت» والمكالمة راحت.
        # وده بيخلّي أي تقرير ناقص من غير ما حد يعرف ليه.
        logger.exception('log_call failed: %s', e)
        return error_response('المكالمة ماتسجّلتش — جرّب تاني', 500)

    _public_feed(request.user_id, 'call_made', 'عمل مكالمة', '📞', lead_id)
    return jsonify({'success': True, 'xp_earned': xp_config['xp'],
                    'outcome': outcome})


@app.route('/api/actions/call/outcomes', methods=['GET'])
@require_auth
def call_outcomes():
    """قايمة النتايج المسموح بيها — الواجهة بتبني منها الأزرار."""
    return success_response({'outcomes': [
        {'value': k, 'label': v} for k, v in CALL_OUTCOMES.items()]})


@app.route('/api/actions/close-deal', methods=['POST'])
@rate_limit('close_deal', max_per_min=20)
def close_deal():
    """إغلاق صفقة 🎉 (+ XP كبير + عملات)"""
    # ⚠️ نفس منع التيلي سيلز اللي في change_lead_status (سطر ~1592) —
    # المسار ده تاني لقفل صفقة بيدّي XP القفل مباشرة، وكان من غير
    # الحارس ده أي تيلي سيلز يقدر يقفل هنا من غير ما يعدّي على المنع
    # اللي مفروض يبقى النقطة الوحيدة. الاتنين لازم يتحدّثوا مع بعض.
    if _my_role() == 'telesales':
        return error_response(
            'التيلي سيلز مايقفلش صفقات — حوّل الليد لمندوب مبيعات', 403)
    data = request.json or {}
    lead_id = data.get('lead_id')
    deal_value = data.get('deal_value', 0)
    notes = data.get('notes')

    # حدّث حالة الليد (لو في lead_id)
    if lead_id:
        # ⚠️ **فحص الملكية كان ناقص.** المسار ده بيقفل صفقة على ليد
        # برقمه، وماكانش بيتأكد إن الليد ده بتاع اللي بيطلب أصلاً —
        # يعني أي مندوب يقدر يقفل صفقة على ليد زميله وياخد الـXP.
        # `lead_guard` هو نفس الفحص المستخدم في كل مسارات الليد.
        blocked = lead_guard(lead_id)
        if blocked:
            return blocked

        # ⚠️ **منع تكرار المكافأة.** المسار مفيهوش أي حارس، فنداءين
        # على نفس الليد = XP وعملات وعدّاد صفقات مرتين. ده مهم
        # دلوقتي أكتر من الأول لأن الواجهة بقت بتنده المسار ده فعلاً
        # (كان مالوش أي مستهلك)، والضغط المزدوج على زرار حاجة عادية.
        with quiet('قراءة حالة الليد قبل قفل الصفقة'):
            _cur = db.table('leads').select('status').eq(
                'id', lead_id).single().execute()
            if (_cur.data or {}).get('status') == 'closed_won':
                return error_response('الصفقة دي مقفولة خلاص', 409)

        db.table('leads').update({
            'status': 'closed_won',
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', lead_id).execute()

    # 🎮 XP + Coins كبيرة! (with Power Hour multiplier)
    xp_config = XP_CONFIG['deal_closed']
    ph_mult = get_power_hour_multiplier()

    # بونص حسب قيمة الصفقة
    bonus_multiplier = 1.0
    if deal_value > 1000000:   # أكتر من مليون
        bonus_multiplier = 3.0
    elif deal_value > 500000:
        bonus_multiplier = 2.0
    elif deal_value > 100000:
        bonus_multiplier = 1.5

    skill_mult = get_skill_xp_multiplier(request.user_id, 'deal_closed')
    final_xp = int(xp_config['xp'] * bonus_multiplier * ph_mult * skill_mult)
    final_coins = int(xp_config['coins'] * bonus_multiplier * ph_mult)

    try:
        # أدي المكافأة
        xp_result = db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp': final_xp,
            'p_coins': final_coins,
            'p_reason': f'إغلاق صفقة بقيمة {deal_value}',
            'p_ref_type': 'action',
        }).execute()

        # سجل الأكشن
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id': lead_id,
            'action': 'deal_closed',
            'xp_earned': final_xp,
            'coins_earned': final_coins,
            'details': {
                'deal_value': deal_value,
                'bonus_multiplier': bonus_multiplier,
                'notes': notes
            }
        }).execute()

        # حدّث إحصائيات الموظف (atomic)
        db.rpc('increment_employee_counter', {
            'p_employee_id': request.user_id,
            'p_counter':     'total_deals',
            'p_delta':       1,
        }).execute()

        leveled_up = xp_result.data.get('leveled_up', False) if xp_result.data else False
    except Exception:
        leveled_up = False

    # 🔔 Webhook + Email trigger
    with quiet():
        emp = db.table('employees').select('full_name,email').eq('id', request.user_id).single().execute().data or {}
        fire_webhooks('deal_closed', {
            'employee_id': request.user_id,
            'employee_name': emp.get('full_name'),
            'lead_id': lead_id,
            'deal_value': deal_value,
            'xp_earned': final_xp,
        })
        if emp.get('email'):
            send_email(
                emp['email'],
                '🏆 صفقة جديدة مغلقة!',
                f'<h2>مبروك يا {emp.get("full_name", "")}! 🎉</h2>'
                f'<p>تم إغلاق صفقة بقيمة <strong>{deal_value:,}</strong> بنجاح.</p>'
                f'<p>كسبت <strong>{final_xp} XP</strong> و <strong>{final_coins} عملة</strong>.</p>',
            )

    return jsonify({
        'success': True,
        'xp_earned': final_xp,
        'coins_earned': final_coins,
        'bonus_multiplier': bonus_multiplier,
        'leveled_up': leveled_up
    })


# ==================== PRESENCE ====================

@app.route('/api/presence/status', methods=['POST'])
@require_auth
def update_presence():
    """Update player status (working, on_break, idle, in_meeting)."""
    data = request.get_json(silent=True) or {}
    status = data.get('status', 'working')
    if status not in ('working', 'on_break', 'idle', 'in_meeting', 'offline'):
        return error_response('invalid status', 400)
    try:
        db.table('employees').update({'status': status, 'updated_at': 'now()'}).eq('id', request.user_id).execute()
        return success_response({'status': status})
    except Exception:
        # status column may not exist yet
        return success_response({'status': status})


@app.route('/api/presence/online', methods=['GET'])
@require_auth
def get_online_users():
    """Get list of online users with their status."""
    try:
        res = db.table('employees').select('id, full_name, level, title, avatar_color, status, stamina').neq('status', 'offline').eq('is_active', True).execute()
        return success_response({'users': res.data or []})
    except Exception:
        try:
            res = db.table('employees').select('id, full_name, level, title').eq('is_active', True).execute()
            return success_response({'users': res.data or []})
        except Exception:
            return success_response({'users': []})


# ==================== GARAGE (VEHICLES) ====================

@app.route('/api/garage', methods=['GET'])
@require_auth
def get_garage():
    """عربيات الجراج مع حالة الملكية والاختيار (للعبة المدينة 3D)."""
    try:
        emp = db.table('employees').select('level, syb_coins, selected_vehicle').eq(
            'id', request.user_id).single().execute()
        coins = emp.data.get('syb_coins', 0)
        level = emp.data.get('level', 1)
        selected = emp.data.get('selected_vehicle')
    except Exception:
        coins, level, selected = 0, 1, None

    try:
        items = db.table('store_items').select('*').eq(
            'item_type', 'vehicle').eq('is_available', True).order('coin_price').execute()
        vehicles = items.data or []
    except Exception:
        vehicles = []

    owned_ids = set()
    try:
        purchased = db.table('employee_purchases').select('item_id').eq(
            'employee_id', request.user_id).execute()
        owned_ids = {p['item_id'] for p in (purchased.data or [])}
    except Exception:
        logger.debug('عطل مكتوم في app.py:2452', exc_info=True)

    for v in vehicles:
        eff = v.get('effect') or {}
        free = v.get('coin_price', 0) == 0 or eff.get('starter')
        v['owned'] = bool(free or v['id'] in owned_ids)
        v['can_afford'] = coins >= v.get('coin_price', 0)
        v['level_met'] = level >= v.get('level_required', 0)
        v['can_buy'] = (not v['owned']) and v['can_afford'] and v['level_met']
        v['selected'] = (selected == v['id'])
        v['model'] = eff.get('model')
        v['color'] = eff.get('color')

    # If nothing chosen yet, mark the first owned vehicle as the active one.
    if not any(v.get('selected') for v in vehicles):
        for v in vehicles:
            if v['owned']:
                v['selected'] = True
                break

    return jsonify({'vehicles': vehicles, 'my_coins': coins, 'my_level': level})


@app.route('/api/garage/select', methods=['POST'])
@require_auth
def select_vehicle():
    """اختيار عربية مملوكة لتكون العربية الحالية."""
    data = request.json or {}
    item_id = data.get('item_id')
    if not item_id:
        return error_response('item_id مطلوب', 400)
    try:
        item = db.table('store_items').select('*').eq('id', item_id).eq(
            'item_type', 'vehicle').single().execute()
    except Exception:
        return error_response('العربية غير موجودة', 404)

    eff = (item.data or {}).get('effect') or {}
    owned = bool(item.data.get('coin_price', 0) == 0 or eff.get('starter'))
    if not owned:
        try:
            p = db.table('employee_purchases').select('id').eq(
                'employee_id', request.user_id).eq('item_id', item_id).limit(1).execute()
            owned = bool(p.data)
        except Exception:
            owned = False
    if not owned:
        return error_response('لازم تشتري العربية الأول', 403)

    try:
        db.table('employees').update({'selected_vehicle': item_id}).eq(
            'id', request.user_id).execute()
    except Exception as e:
        return error_response(f'تعذّر حفظ الاختيار: {str(e)}', 500)

    return jsonify({'ok': True, 'model': eff.get('model'), 'color': eff.get('color')})


# ==================== EMPLOYEE PROFILE ====================

@app.route('/api/me', methods=['GET'])
@require_auth
@cached_response(ttl=10)
def get_profile():
    """بروفايل الموظف الحالي (يتخزن مؤقتاً 10 ثوانٍ لتخفيف الضغط)"""
    try:
        emp = db.table('employees').select('*').eq(
            'id', request.user_id
        ).single().execute()
    except Exception:
        return error_response('الموظف غير موجود', 404)

    # جيب المشتريات النشطة (الجدول ممكن مش موجود)
    purchases_data = []
    try:
        purchases = db.table('employee_purchases').select(
            '*, store_items(name, icon, item_type)'
        ).eq('employee_id', request.user_id).eq('is_active', True).execute()
        purchases_data = purchases.data
    except Exception:
        logger.debug('عطل مكتوم في app.py:2532', exc_info=True)

    # جيب عدد المهمات المعلقة
    pending_count = 0
    try:
        pending_quests = db.table('quests').select(
            'id', count='exact'
        ).eq('employee_id', request.user_id).eq('status', 'pending').execute()
        pending_count = pending_quests.count
    except Exception:
        logger.debug('عطل مكتوم في app.py:2542', exc_info=True)

    return jsonify({
        'employee': emp.data,
        'active_purchases': purchases_data,
        'pending_quests': pending_count,
        # ⚠️ الواجهة **لازم** تعرف ده من السيرفر مش تحسبه بنفسها.
        # الاستثناء بالشخص، والواجهة عندها الدور بس — فلو حسبته
        # محليًا هتقفل التسويق على محمد العدل رغم إنه مسموح له.
        # `accounts` بتتحسب في السيرفر عشان الواجهة ماتخمّنش:
        # الشرط إيميل **أو** دور، والواجهة عندها الدور بس.
        'perms': {'marketing': can_see_marketing(request.user_id),
                  # اتوسّعت للأدمن والمدير؛ `downloads` تحتها
                  # فضلت للأونر وحده عن قصد.
                  'accounts': can_manage_accounts(request.user_id),
                  'downloads': is_accounts_owner(request.user_id)},
    })


@app.route('/api/me/language', methods=['POST'])
@require_auth
def set_my_language():
    """يحفظ لغة الواجهة اللي الموظف مختارها.

    ⚠️ ده **تفضيل** مش تعديل حساب، عشان كده مش داخل تحت قفل
    «الحسابات لحسين»: الموظف بيغيّر لغته هو بس، والقيمة الوحيدة
    المسموحة `ar` أو `en`.

    السيرفر محتاجها عشان الإشعارات — دي الحاجة الوحيدة اللي
    بتوصل للموظف من غير ما تعدّي على المتصفح.
    """
    lang = ((request.get_json(silent=True) or {}).get('lang') or '').strip().lower()
    if lang not in ('ar', 'en'):
        return error_response('اللغة لازم تكون ar أو en', 400)
    try:
        db.table('employees').update({'language': lang}).eq(
            'id', request.user_id).execute()
        invalidate_lang_cache(request.user_id)
        return success_response({'lang': lang})
    except Exception as e:
        return error_response(f'فشل حفظ اللغة: {e}', 500)


@app.route('/api/me/push-token', methods=['POST'])
@require_auth
def register_push_token():
    body = request.get_json() or {}
    tok = (body.get('token') or '').strip()
    if not tok:
        return error_response('token required', 400)
    plat = body.get('platform', 'android')
    with quiet():
        existing = db.table('device_tokens').select('id').eq('token', tok).execute()
        if existing.data:
            db.table('device_tokens').update({'employee_id': request.user_id, 'platform': plat, 'updated_at': datetime.utcnow().isoformat()}).eq('token', tok).execute()
        else:
            db.table('device_tokens').insert({'employee_id': request.user_id, 'token': tok, 'platform': plat}).execute()
    return success_response({'ok': True}, 'تم تسجيل الجهاز')


@app.route('/api/me/profile', methods=['PATCH'])
@require_auth
def update_my_profile():
    """الموظف يعدّل بياناته الشخصية هو بس: الاسم، الباسورد، والصورة.
    مفيش أي تعديل على موظفين تانيين من هنا — الـ user_id بييجي من التوكن."""
    try:
        body = request.get_json() or {}
        updates = {}

        # الاسم الكامل
        full_name = (body.get('full_name') or '').strip()
        if full_name:
            if len(full_name) < 2 or len(full_name) > 80:
                return error_response('الاسم لازم يكون بين 2 و 80 حرف', 400)
            updates['full_name'] = full_name

        # بيانات التواصل اللي بتظهر للعميل في العروض
        for _f in ('phone', 'whatsapp', 'work_email', 'job_title', 'brn_number'):
            if _f in body:
                _v = (body.get(_f) or '').strip()
                if len(_v) > 120:
                    return error_response('قيمة طويلة جداً', 400)
                updates[_f] = _v or None

        # الصورة الشخصية (data URL مضغوطة من المتصفح — بتتخزن في avatar_url)
        avatar = body.get('avatar')
        if avatar:
            if not isinstance(avatar, str) or not avatar.startswith('data:image/'):
                return error_response('صيغة الصورة غير صحيحة', 400)
            if len(avatar) > 400_000:
                return error_response('الصورة كبيرة — اختر صورة أصغر', 400)
            updates['avatar_url'] = avatar

        if updates:
            db.table('employees').update(updates).eq('id', request.user_id).execute()

        # تغيير الباسورد (عن طريق Supabase Auth Admin بالـ service key)
        password = body.get('password')
        if password:
            if len(password) < 6:
                return error_response('الباسورد لازم يكون 6 أحرف على الأقل', 400)
            try:
                supabase.auth.admin.update_user_by_id(
                    request.user_id, {'password': password}
                )
            except Exception as pe:
                return error_response(f'فشل تغيير الباسورد: {str(pe)}', 500)

        if not updates and not password:
            return error_response('مفيش بيانات للتحديث', 400)

        return success_response(
            {'updated': list(updates.keys()) + (['password'] if password else [])},
            'تم حفظ بياناتك بنجاح ✅')
    except Exception as e:
        return error_response(f'Profile Update Error: {str(e)}', 500)


@app.route('/api/me/mode', methods=['PATCH'])
@require_auth
def toggle_professional_mode():
    """الموظف يبدّل بين الوضع الاحترافي ووضع اللعب"""
    try:
        body = request.get_json() or {}
        mode = bool(body.get('professional_mode', False))
        db.table('employees').update(
            {'professional_mode': mode}
        ).eq('id', request.user_id).execute()
        return success_response({'professional_mode': mode},
                                'تم التبديل للوضع الاحترافي ✅' if mode else 'تم التبديل لوضع اللعب 🎮')
    except Exception as e:
        if 'professional_mode' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return success_response({'professional_mode': mode},
                                    'شغّل schema_complete.sql في Supabase لتفعيل هذه الميزة')
        return error_response(f"Mode Toggle Error: {str(e)}", 500)


@app.route('/api/me/stats', methods=['GET'])
@require_auth
@cached_response(ttl=20)
def get_my_stats():
    """إحصائيات مفصلة للموظف (مخزن مؤقتاً 20 ثانية)"""
    days = int(request.args.get('days', 7))
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()

    try:
        actions = db.table('actions_log').select('action, xp_earned, coins_earned, created_at').eq(
            'employee_id', request.user_id
        ).gte('created_at', since).execute()
    except Exception:
        return success_response({'stats': {'messages_sent':0,'calls_made':0,'deals_closed':0,'meetings_booked':0,'total_xp':0,'total_coins':0,'daily_breakdown':{},'deals_closed_total':0}, 'period_days': days})

    # حسب الإحصائيات
    stats = {
        'messages_sent': 0,
        'calls_made': 0,
        'deals_closed': 0,
        'meetings_booked': 0,
        'total_xp': 0,
        'total_coins': 0,
        'daily_breakdown': {}
    }

    for action in (actions.data or []):
        stats['total_xp'] += action['xp_earned']
        stats['total_coins'] += action['coins_earned']

        if action['action'] == 'whatsapp_sent':
            stats['messages_sent'] += 1
        elif action['action'] == 'call_made':
            stats['calls_made'] += 1
        elif action['action'] == 'deal_closed':
            stats['deals_closed'] += 1
        elif action['action'] == 'meeting_booked':
            stats['meetings_booked'] += 1

        # التقسيم اليومي
        day = action['created_at'][:10]
        if day not in stats['daily_breakdown']:
            stats['daily_breakdown'][day] = {'xp': 0, 'actions': 0}
        stats['daily_breakdown'][day]['xp'] += action['xp_earned']
        stats['daily_breakdown'][day]['actions'] += 1

    return jsonify({'stats': stats, 'period_days': days})


# ═══════════════════════════════════════════════════════════════
# DOCUMENT ARCHIVE
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ تنزيل المستندات مقصور على الأدمن والأونر بس — طلب حسين صراحةً.
# الرفع يفضل مفتوح لأي حد (مفيش مشكلة فيه). الأونر بياخد رابط التنزيل
# على طول، والأدمن لازم يطلب ويستنى موافقة أونر على المستند بالتحديد
# (`_DOWNLOAD_APPROVAL_TTL_H` ساعات صلاحية بعد الموافقة). أي دور تاني
# مايشوفش رابط تنزيل خالص، ولا يقدر يطلب واحد.
_DOWNLOAD_APPROVAL_TTL_H = 2


def _gate_document_download(doc_row):
    """يوقّع رابط التنزيل بس لو مسموح، وإلا بيشيله ويحط علم بدل منه.

    بتتنده على كل صف مستند قبل ما يوصل للواجهة — في `/api/documents`
    و`/api/personal-records/*`. المكانين دول هما المصدر الوحيد لتوقيع
    الروابط في الكود كله (`sign_file_url` مالهاش نداء تالت)، فالبوابة
    هنا كافية من غير ما نلمس مسار تقديم الملفات نفسه.
    """
    raw_url = doc_row.get('file_url')
    if not raw_url:
        return
    role = _my_role()
    if role == 'owner':
        doc_row['file_url'] = sign_file_url(raw_url, uid=request.user_id)
        return
    doc_row['file_url'] = None
    if role != 'admin':
        return
    try:
        recent = db.table('workflows').select('responded_at').eq('type', 'document_download') \
            .eq('entity_id', doc_row.get('id')).eq('requested_by', request.user_id) \
            .eq('status', 'approved').order('responded_at', desc=True).limit(1).execute().data
        if recent and recent[0].get('responded_at'):
            approved_at = datetime.fromisoformat(recent[0]['responded_at'].replace('Z', '+00:00')).replace(tzinfo=None)
            if (datetime.utcnow() - approved_at).total_seconds() < _DOWNLOAD_APPROVAL_TTL_H * 3600:
                doc_row['file_url'] = sign_file_url(raw_url, uid=request.user_id)
                return
    except Exception:
        logger.debug('عطل مكتوم في فحص موافقة تنزيل مستند', exc_info=True)
    doc_row['download_locked'] = 'needs_owner_approval'


@app.route('/api/documents/<doc_id>/request-download', methods=['POST'])
@check_role(['admin'])
@rate_limit('doc_download_request', max_per_min=20)
def request_document_download(doc_id):
    """الأدمن بيطلب تنزيل مستند بعينه — الأونر بس يقدر يوافق. الأونر
    نفسه مش محتاج المسار ده، رابطه بيتوقّع مباشرة في `/api/documents`."""
    try:
        doc = db.table('documents').select('id, file_url, file_name').eq(
            'id', doc_id).is_('deleted_at', 'null').single().execute().data
        if not doc:
            return error_response('المستند مش موجود', 404)

        recent = db.table('workflows').select('responded_at').eq('type', 'document_download') \
            .eq('entity_id', doc_id).eq('requested_by', request.user_id) \
            .eq('status', 'approved').order('responded_at', desc=True).limit(1).execute().data
        if recent and recent[0].get('responded_at'):
            approved_at = datetime.fromisoformat(recent[0]['responded_at'].replace('Z', '+00:00')).replace(tzinfo=None)
            if (datetime.utcnow() - approved_at).total_seconds() < _DOWNLOAD_APPROVAL_TTL_H * 3600:
                return success_response({'status': 'approved', 'file_url': sign_file_url(doc['file_url'], uid=request.user_id)})

        pending = db.table('workflows').select('id').eq('type', 'document_download') \
            .eq('entity_id', doc_id).eq('requested_by', request.user_id) \
            .eq('status', 'pending').limit(1).execute().data
        if pending:
            return success_response({'status': 'pending'}, 'الطلب لسه مستنّي موافقة الأونر ⏳')

        db.table('workflows').insert({
            'type': 'document_download', 'entity_type': 'document', 'entity_id': doc_id,
            'requested_by': request.user_id, 'status': 'pending',
            'notes': f"طلب تنزيل مستند: {doc.get('file_name') or doc_id}",
        }).execute()

        with quiet():
            me = db.table('employees').select('full_name').eq('id', request.user_id).single().execute().data or {}
            owners = db.table('employees').select('id').eq('role', 'owner').eq('is_active', True).execute().data or []
            for o in owners:
                db.table('activity_feed').insert({
                    'employee_id': o['id'], 'event_type': 'document_download_request',
                    'title': f"📄 {me.get('full_name', 'أدمن')} طلب تنزيل مستند: {doc.get('file_name') or ''}",
                    'message': '', 'icon': '📄', 'is_public': False,
                    'metadata': {'document_id': doc_id, 'requested_by': request.user_id},
                }).execute()
                send_push_to_employee(o['id'], '📄 طلب تنزيل مستند',
                                       f"{me.get('full_name', 'أدمن')} محتاج موافقتك على تنزيل مستند")

        return success_response({'status': 'pending'}, 'الطلب اتبعت لصاحب النظام للموافقة ✅')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/documents', methods=['GET'])
@require_auth
def list_documents():
    """قائمة المستندات (مع تصفية حسب entity_type + entity_id + category)."""
    try:
        q = db.table('documents').select('*, employees(full_name)').is_('deleted_at', 'null').order('uploaded_at', desc=True)
        et = request.args.get('entity_type')
        eid = request.args.get('entity_id')
        cat = request.args.get('category')
        if et:
            q = q.eq('entity_type', et)
        if eid:
            q = q.eq('entity_id', eid)
        if cat:
            q = q.eq('category', cat)
        limit = min(int(request.args.get('limit', 100)), 500)
        result = q.limit(limit).execute()
        rows = result.data or []

        # 🔒 المستندات الشخصية (جواز/هوية/إقامة/شهادة راتب/عقد) — لصاحبها وللأدمن فقط
        if not _is_admin_user():
            uid = str(request.user_id)
            rows = [
                d for d in rows
                if not (d.get('entity_type') in ('employee', 'lead')
                        and d.get('category') in _PERSONAL_DOC_CATS
                        and not (d.get('entity_type') == 'employee' and str(d.get('entity_id')) == uid))
            ]

        # 🔒 المستندات الشخصية تظهر في صفحة الملف الشخصي بس — حتى للأدمن.
        # المكتبة العامة بتتفتح جنب صور العقارات وفي اجتماعات وعلى شاشة
        # مشاركة؛ جواز موظف مالوش لازمة يبان هناك. الوصول ليها من
        # /api/personal-records اللي بيطلب entity_id صريح.
        if not (eid and et in ('employee', 'lead')):
            rows = [
                d for d in rows
                if not (d.get('entity_type') in ('employee', 'lead')
                        and d.get('category') in _PERSONAL_DOC_CATS)
            ]
        # ── اسم صاحب الملف ──
        # ⚠️ بيتحسب **بعد** فلاتر الخصوصية فوق، على الصفوف اللي
        # فضلت بس. لو اتحسب قبلها، كنا هنجيب أسماء أصحاب ملفات
        # المستخدم مش مفروض يشوفها أصلاً.
        #
        # وملحوظة: `employees(full_name)` اللي في الـselect ده اسم
        # **اللي رفع** الملف، مش صاحبه. الاتنين بيختلفوا كتير —
        # الأدمن بيرفع مستندات لموظفين، فالكرت كان بيقول اسم
        # الأدمن على ملف بتاع حد تاني.
        _owner_name(rows)

        # التوقيع بيتحط **بعد** الفلترة — اللي اتشال من القائمة
        # مابياخدش رابط صالح، فمايقدرش يفتح الملف حتى لو خمّن المسار
        #
        # ⚠️ التنزيل الفعلي (مش مجرد الظهور في القايمة) مقصور على
        # الأدمن والأونر — طلب حسين صراحةً. الرفع يفضل مفتوح للكل.
        for d in rows:
            _gate_document_download(d)
        return jsonify({'documents': rows})
    except Exception as e:
        return error_response(str(e), 500)


def _owner_name(rows):
    """
    بيحط `owner_name` على كل صف — اسم الموظف أو الليد اللي الملف بتاعه.

    من غيره الأرشيف بيقول «👤 موظف» وبس، ومحدش يعرف أنهي موظف —
    فمكتبة فيها ٥٠٠ ملف بتبقى مالهاش لازمة.

    بيفشل **صامت للأسماء بس**: لو الاستعلام وقع، الملفات بتترجع
    من غير اسم بدل ما الصفحة كلها تقع. الاسم تحسين عرض، مش شرط
    للوصول للملف.
    """
    by_type = {}
    for d in rows:
        eid, et = d.get('entity_id'), d.get('entity_type')
        if eid and et in ('employee', 'lead'):
            by_type.setdefault(et, set()).add(eid)

    names = {}
    for et, table, col in (('employee', 'employees', 'full_name'),
                           ('lead', 'leads', 'name')):
        ids = by_type.get(et)
        if not ids:
            continue
        try:
            got = db.table(table).select(f'id, {col}').in_(
                'id', list(ids)).execute().data or []
            for r in got:
                names[(et, r['id'])] = r.get(col)
        except Exception as e:
            logger.warning('تعذّر جلب أسماء %s للأرشيف: %s', table, e)

    for d in rows:
        d['owner_name'] = names.get((d.get('entity_type'), d.get('entity_id')))


_UUID_RE = re.compile(
    r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
    r'[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
)


def _clean_uuid(raw):
    """
    خانة اختيارية بتتخزّن في عمود UUID.

    من غير الفحص ده أي نص (فاضي أو كلام عادي) بيوصل لـPostgreSQL
    وبيرجّع خطأ خام `22P02: invalid input syntax for type uuid`
    مالوش أي معنى للمستخدم. الفاضي → NULL، والغلط → ValueError
    برسالة عربية واضحة.
    """
    val = (raw or '').strip()
    if not val:
        return None
    if not _UUID_RE.match(val):
        raise ValueError(
            'خانة "ID المرتبط" لازم تكون UUID (زي '
            '123e4567-e89b-12d3-a456-426614174000) أو سيبها فاضية'
        )
    return val.lower()


@app.route('/api/documents', methods=['POST'])
@require_auth
@rate_limit('doc_upload', max_per_min=20)
def upload_document_meta():
    """تسجيل مستند جديد. يقبل JSON (file_url جاهز) أو multipart/form-data (رفع فعلي)."""
    try:
        # Check if this is a file upload (multipart) or metadata-only (JSON)
        if request.content_type and 'multipart' in request.content_type:
            # --- Actual file upload to local storage ---
            f = request.files.get('file')
            if not f:
                return error_response('الملف مطلوب', 400)
            title = request.form.get('title', f.filename or 'بدون عنوان')
            entity_type = request.form.get('entity_type', 'general')
            if entity_type not in ('employee', 'lead', 'transaction', 'property', 'contract', 'general'):
                return error_response('entity_type غير صحيح', 400)
            try:
                entity_id = _clean_uuid(request.form.get('entity_id'))
            except ValueError as e:
                # قبل الحفظ على القرص — مفيش ملف يتيم لو الإدخال غلط
                return error_response(str(e), 400)
            try:
                file_info = storage_local.save_file(f, category='documents')
            except storage_local.UnsafeFileType as e:
                # رسالة واضحة للمستخدم بدل 500 مبهم
                return error_response(str(e), 400)
            record = {
                'title': title[:200],
                'description': (request.form.get('description') or '')[:1000] or None,
                'file_url': file_info['file_url'],
                'file_name': file_info['file_name'],
                'file_size': file_info['file_size'],
                'mime_type': file_info['mime_type'],
                'entity_type': entity_type,
                'entity_id': entity_id,
                'category': (request.form.get('category') or 'other')[:50],
                'tags': json.loads(request.form.get('tags', '[]')),
                'uploaded_by': request.user_id,
                'metadata': json.loads(request.form.get('metadata', '{}')),
            }
        else:
            # --- JSON metadata only (legacy: file_url already exists) ---
            body = request.get_json() or {}
            required = ['title', 'file_url', 'file_name', 'entity_type']
            for k in required:
                if not body.get(k):
                    return error_response(f'الحقل {k} مطلوب', 400)
            if body['entity_type'] not in ('employee', 'lead', 'transaction', 'property', 'contract', 'general'):
                return error_response('entity_type غير صحيح', 400)
            try:
                entity_id = _clean_uuid(body.get('entity_id'))
            except ValueError as e:
                return error_response(str(e), 400)
            record = {
                'title': body['title'][:200],
                'description': (body.get('description') or '')[:1000] or None,
                'file_url': body['file_url'],
                'file_name': body['file_name'][:255],
                'file_size': body.get('file_size'),
                'mime_type': (body.get('mime_type') or '')[:100] or None,
                'entity_type': body['entity_type'],
                'entity_id': entity_id,
                'category': (body.get('category') or 'other')[:50],
                'tags': body.get('tags') or [],
                'uploaded_by': request.user_id,
                'metadata': body.get('metadata') or {},
            }
        # 🔒 رفع مستند شخصي (جواز/هوية/إقامة/راتب/عقد) — الأدمن أو صاحبه فقط
        if (record.get('entity_type') in ('employee', 'lead')
                and record.get('category') in _PERSONAL_DOC_CATS
                and not _is_admin_user()
                and not (record.get('entity_type') == 'employee'
                         and str(record.get('entity_id')) == str(request.user_id))):
            return error_response('غير مصرّح برفع مستندات شخصية لغيرك', 403)

        r = db.table('documents').insert(record).execute()
        return success_response({'document': (r.data or [None])[0]}, 'تم رفع المستند')
    except ValueError as ve:
        return error_response(str(ve), 413)
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/documents/<doc_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@rate_limit('doc_delete', max_per_min=20)
@audit_log('document_deleted', 'document')
def delete_document(doc_id):
    """حذف مستند (soft delete)."""
    try:
        db.table('documents').update({
            'deleted_at': datetime.utcnow().isoformat()
        }).eq('id', doc_id).execute()
        return success_response(None, 'تم الحذف')
    except Exception as e:
        return error_response(str(e), 500)


# حجم صفحة تقرير الموظفين. مربوط بـ`PGRST_DB_MAX_ROWS` في
# docker-compose.yml — لو اتغيّر هناك لازم يتغيّر هنا، وإلا الصفحة
# بترجع ناقصة والـloop بيقف بدري ويعدّ نص الليدز.
_REPORT_PAGE = int(os.getenv('REPORT_PAGE_SIZE', 10000))


@app.route('/api/admin/employees/report', methods=['GET'])
@check_role(['admin', 'manager'])
# ⚠️ الكاش مش تحسين تجميلي — هو اللي بيمنع أسوأ حِمل في النظام.
#
# الشريط الجانبي في شاشة الليدز كان بينده المسار ده **كل ٥ ثواني**
# لكل أدمن/مدير فاتح النظام، والمسار كان بيسحب كل صفوف `leads`
# (صفحتين × ١٠٠٠٠ صف) ويعدّهم في بايثون. يعني ٢٠ ألف صف على الشبكة
# كل ٥ ثواني لكل مستخدم — والقاعدة بتقف، وكل الشاشات بتبقى بطيئة.
#
# اتصلّح على تلات مستويات مع بعض:
#   ١. الواجهة بقت تنده كل ٢٠ ثانية و**وهي ظاهرة بس**.
#   ٢. العدّ بقى `GROUP BY` في القاعدة (`employees_lead_report`).
#   ٣. الكاش ده بيجمّع طلبات الأجهزة/التبويبات المتعددة في نداء واحد.
@cached_response(ttl=20)
def employees_lead_report():
    """تقرير شامل: كل موظف وكام ليد أخد + توزيع الحالات + نشاطه."""
    try:
        emps = db.table('employees').select(
            'id, full_name, email, role, total_calls, total_messages, total_deals'
        ).eq('is_active', True).execute().data or []
        from collections import defaultdict
        agg = defaultdict(lambda: defaultdict(int))
        unassigned_n = 0

        # المسار السريع: التجميع بيتعمل في القاعدة ويرجّع عشرات الصفوف
        # بدل عشرات الآلاف. لو الـRPC لسه ماترحّلش (النشر بيسبق الترحيل)
        # بنقع على المسار القديم تحت من غير ما حاجة تكسر.
        aggregated = False
        try:
            rpc_rows = db.rpc('employees_lead_report', {}).execute().data
            # ⚠️ الفحص ده مش شكلي. RPC مش موجود بيرجّع شكل تاني خالص
            # (dict أو None) — والحلقة تحت كانت هتلف على مفاتيح الـdict
            # وترمي AttributeError جوّه `try`، فالسقوط للمسار القديم
            # كان بيتم بالصدفة مش بالتصميم.
            if not isinstance(rpc_rows, list):
                raise TypeError('employees_lead_report مرجّعش قايمة')
            for r in rpc_rows:
                aid = r.get('assigned_to')
                cnt = int(r.get('n') or 0)
                if not aid:
                    unassigned_n += cnt
                    continue
                agg[aid]['total'] += cnt
                agg[aid][r.get('status') or 'new'] += cnt
            aggregated = True
        except Exception:
            logger.warning('employees_lead_report RPC مش متاح — رجعنا للعدّ في التطبيق',
                           exc_info=True)

        page = 0
        while not aggregated:
            # ⚠️ `is_active` كان ناقص — فالتقرير كان بيعدّ النسخ المدموجة
            # المعطّلة كمان. النتيجة إن الشريط الجانبي بيقول ٥ ليدز وشاشة
            # الليدز نفسها بتقول ٢ على نفس الصفحة. رقمين متعارضين قدام
            # المستخدم أسوأ من رقم واحد ناقص.
            # الصفحة كانت ١٠٠٠ — يعني ١١ ذهاب وعودة لـ١٠,٤٨٦ ليد،
            # والمسار ده بيتنده كل ما تتفتح شاشة الليدز. PostgREST
            # مضبوط على `PGRST_DB_MAX_ROWS=10000` (شوف docker-compose)
            # فـ١٠,٠٠٠ هو أكبر صفحة مسموحة، ومعاها بقت ذهابين بس.
            rows = db.table('leads').select('assigned_to, status').eq(
                'is_active', True).range(
                page * _REPORT_PAGE, page * _REPORT_PAGE + _REPORT_PAGE - 1
            ).execute().data or []
            for l in rows:
                aid = l.get('assigned_to')
                if not aid:
                    # ⚠️ كان `continue` مجرّد — فـ`agg[None]` مكانش بيتكوّن
                    # أبداً، والرد تحت بيقرا `agg.get(None)` فبيرجّع **صفر
                    # دايماً**. عدّاد الأرشيف في شريط الليدز كان مستحيل
                    # يطلع رقم غير صفر — مقياس مكسور من ناحية البناء
                    # نفسها، مش قيمة غلط.
                    unassigned_n += 1
                    continue
                agg[aid]['total'] += 1
                agg[aid][l.get('status') or 'new'] += 1
            if len(rows) < _REPORT_PAGE:
                break
            page += 1
            if page > 100:
                break
        report = []
        for e in emps:
            a = agg.get(e['id'], {})
            report.append({
                'id': e['id'], 'name': e.get('full_name') or e.get('email'), 'role': e.get('role'),
                'total_leads': a.get('total', 0),
                'by_status': {k: v for k, v in a.items() if k != 'total'},
                'calls': e.get('total_calls', 0), 'messages': e.get('total_messages', 0), 'deals': e.get('total_deals', 0),
            })
        report.sort(key=lambda x: x['total_leads'], reverse=True)
        return success_response({'report': report, 'unassigned': unassigned_n})
    except Exception as e:
        return error_response(f'فشل التقرير: {str(e)}', 500)


@app.route('/api/admin/employees/<user_id>/profile', methods=['GET'])
@require_auth
@cached_response(ttl=20)
def admin_employee_profile(user_id):
    """بروفايل تفصيلي لموظف — بيانات أساسية + إحصائيات + شارات + آخر النشاطات.

    المسار اسمه admin بس كان محميّ بـ@require_auth بس — أي موظف كان
    يقدر يقرا بروفايل أي زميل (آخر ليداته وإيميله ونشاطه). الواجهة
    مابتفتحوش غير من شاشات الأدمن والمدير، فالتقييد مش بيغيّر أي
    استخدام قايم. الموظف لسه بيشوف بروفايله هو.
    (الكاش per-user — شوف cached_response — فالرفض مابيتخزّنش لغيره.)
    """
    if _my_role() not in ('admin', 'manager', 'owner') and str(user_id) != str(request.user_id):
        return error_response('البروفايل ده مش متاح ليك', 403)
    try:
        # Basic employee info
        emp = db.table('employees').select(
            'id, email, full_name, avatar_color, role, level, title, total_xp, current_xp, '
            'syb_coins, total_deals, total_leads, total_messages, total_calls, '
            'is_active, is_locked, daily_streak, stamina, last_seen_at, created_at'
        ).eq('id', user_id).single().execute()
        emp_data = emp.data
        if not emp_data:
            return error_response('الموظف غير موجود', 404)

        # Last 30 days stats
        since = (datetime.utcnow() - timedelta(days=30)).isoformat()
        actions = db.table('actions_log').select('action, xp_earned, coins_earned, created_at').eq(
            'employee_id', user_id
        ).gte('created_at', since).execute()
        action_rows = actions.data or []
        stats_30d = {
            'messages_sent': sum(1 for a in action_rows if a.get('action') == 'whatsapp_sent'),
            'calls_made': sum(1 for a in action_rows if a.get('action') == 'call_made'),
            'deals_closed': sum(1 for a in action_rows if a.get('action') == 'deal_closed'),
            'meetings_booked': sum(1 for a in action_rows if a.get('action') == 'meeting_booked'),
            'total_xp_30d': sum(a.get('xp_earned', 0) for a in action_rows),
            'total_actions': len(action_rows),
        }

        # Daily breakdown for last 14 days
        daily = {}
        for a in action_rows:
            day = (a.get('created_at') or '')[:10]
            if not day:
                continue
            if day not in daily:
                daily[day] = {'xp': 0, 'actions': 0, 'deals': 0}
            daily[day]['xp'] += a.get('xp_earned', 0)
            daily[day]['actions'] += 1
            if a.get('action') == 'deal_closed':
                daily[day]['deals'] += 1

        # الشارات المكتسبة — الجدول الصحيح user_badges (كان employee_badges الغلط
        # فالشارات كانت بترجع فاضية دايمًا في بروفايل الموظف)
        badges = []
        with quiet():
            b = db.table('user_badges').select(
                'badge_id, earned_at, badges:badge_id(name, description, icon, tier)'
            ).eq('user_id', user_id).execute()
            badges = b.data or []

        # Active leads count
        active_leads = 0
        try:
            r = db.table('leads').select('id', count='exact').eq(
                'assigned_to', user_id
            ).in_('status', ['new', 'contacted', 'interested', 'meeting_set', 'negotiation']).execute()
            active_leads = r.count or 0
        except Exception:
            logger.debug('عطل مكتوم في app.py:2980', exc_info=True)

        # Recent leads (5 most recently updated)
        recent_leads = []
        try:
            r = db.table('leads').select('id, name, phone, status, updated_at').eq(
                'assigned_to', user_id
            ).order('updated_at', desc=True).limit(5).execute()
            recent_leads = r.data or []
        except Exception:
            logger.debug('عطل مكتوم في app.py:2990', exc_info=True)

        # Current rank
        rank_info = {'rank': None, 'total_employees': 0}
        try:
            ranked = db.rpc('get_leaderboard_rank', {'p_employee_id': user_id}).execute()
            if ranked.data:
                rank_info = ranked.data if isinstance(ranked.data, dict) else {'rank': ranked.data}
        except Exception:
            # Fallback: count manually
            try:
                all_emps = db.table('employees').select('id, total_xp').eq('is_active', True).execute().data or []
                sorted_emps = sorted(all_emps, key=lambda e: e.get('total_xp', 0), reverse=True)
                for idx, e in enumerate(sorted_emps):
                    if e['id'] == user_id:
                        rank_info = {'rank': idx + 1, 'total_employees': len(sorted_emps)}
                        break
            except Exception:
                logger.debug('عطل مكتوم في app.py:3008', exc_info=True)

        # ملاحظات الموظف (آخر 50) مع اسم الليد
        notes = []
        try:
            nr = db.table('lead_notes').select(
                'id, note_text, created_at, lead_id, leads:lead_id(name, phone)'
            ).eq('employee_id', user_id).order('created_at', desc=True).limit(50).execute()
            notes = nr.data or []
        except Exception:
            try:
                nr = db.table('lead_notes').select('id, note_text, created_at, lead_id').eq('employee_id', user_id).order('created_at', desc=True).limit(50).execute()
                notes = nr.data or []
            except Exception:
                notes = []

        # سجل إرجاع الليدز لهذا الموظف
        returns = []
        try:
            rr = db.table('lead_return_log').select('id, lead_id, returned_at, reason, returned_by').eq('employee_id', user_id).order('returned_at', desc=True).limit(100).execute()
            returns = rr.data or []
        except Exception:
            returns = []

        # تقييم تلقائي (نجوم 1-5) بناءً على الأداء آخر 30 يوم
        _deals = stats_30d.get('deals_closed', 0)
        _meet = stats_30d.get('meetings_booked', 0)
        _calls = stats_30d.get('calls_made', 0)
        _msgs = stats_30d.get('messages_sent', 0)
        _ret = len(returns)
        _score = _deals * 25 + _meet * 10 + _calls * 1.5 + _msgs * 0.5 - _ret * 8
        if _score >= 120:
            _stars, _label = 5, 'ممتاز'
        elif _score >= 70:
            _stars, _label = 4, 'جيد جداً'
        elif _score >= 35:
            _stars, _label = 3, 'جيد'
        elif _score >= 12:
            _stars, _label = 2, 'مقبول'
        else:
            _stars, _label = 1, 'يحتاج تحسين'
        rating = {'stars': _stars, 'label': _label, 'score': round(_score)}

        return jsonify({
            'employee': emp_data,
            'stats_30d': stats_30d,
            'daily_breakdown': daily,
            'badges': badges,
            'active_leads_count': active_leads,
            'recent_leads': recent_leads,
            'rank': rank_info,
            'notes': notes,
            'returns': returns,
            'return_count': len(returns),
            'rating': rating,
        })
    except Exception as e:
        return error_response(f'فشل التحميل: {str(e)}', 500)


# ═══════════════════════════════════════════════════════════════
# AI BOT ADMIN ENDPOINTS
# ═══════════════════════════════════════════════════════════════

@app.route('/api/admin/bot/conversations', methods=['GET'])
@check_role(['admin', 'manager'])
@cached_response(ttl=10)
def admin_bot_conversations():
    """قائمة محادثات البوت (آخر ٥٠ محادثة)."""
    try:
        state = request.args.get('state')
        q = db.table('bot_conversations').select('*').order('last_message_at', desc=True).limit(50)
        if state:
            q = q.eq('state', state)
        r = q.execute()
        return jsonify({'conversations': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/bot/conversations/<conv_id>/messages', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_bot_messages(conv_id):
    """رسائل محادثة محددة."""
    try:
        r = db.table('bot_messages').select('*').eq(
            'conversation_id', conv_id
        ).order('created_at', desc=False).execute()
        return jsonify({'messages': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/bot/conversations/<conv_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversation_delete')
def admin_delete_bot_conversation(conv_id):
    """حذف محادثة بوت ورسائلها المرتبطة."""
    try:
        # Delete related messages first
        with quiet():
            db.table('bot_messages').delete().eq('conversation_id', conv_id).execute()

        db.table('bot_conversations').delete().eq('id', conv_id).execute()
        return success_response(None, 'تم حذف المحادثة بنجاح')
    except Exception as e:
        return error_response(f"Delete Bot Conversation Error: {str(e)}", 500)


@app.route('/api/admin/bot/conversations/<conv_id>/reset', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversation_reset')
def admin_reset_bot_conversation(conv_id):
    """تصفير محادثة بوت: نمسح الرسائل والحالة عشان نبدأ من نضيف ونختبر صح.
    العميل يرجع لخالد بحالة active وبيانات فاضية، من غير ما نمسح المحادثة نفسها."""
    try:
        with quiet():
            db.table('bot_messages').delete().eq('conversation_id', conv_id).execute()
        db.table('bot_conversations').update({
            'current_bot': 'khaled',
            'state': 'active',
            'customer_data': {},
            'handed_off_to': None,
            'handed_off_at': None,
            'handoff_summary': None,
        }).eq('id', conv_id).execute()
        return success_response(None, 'تم تصفير المحادثة — جاهزة لاختبار جديد')
    except Exception as e:
        return error_response(f"Reset Bot Conversation Error: {str(e)}", 500)


@app.route('/api/admin/bot/conversations/delete-multiple', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('bot_conversations_bulk_delete')
def admin_delete_multiple_bot_conversations():
    """حذف جماعي لمحادثات البوت."""
    try:
        body = request.get_json() or {}
        conv_ids = body.get('ids', [])
        if not conv_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # Delete related messages first
        with quiet():
            db.table('bot_messages').delete().in_('conversation_id', conv_ids).execute()

        db.table('bot_conversations').delete().in_('id', conv_ids).execute()
        return success_response(None, f'تم حذف {len(conv_ids)} من المحادثات بنجاح')
    except Exception as e:
        return error_response(f"Bot Conversations Bulk Delete Error: {str(e)}", 500)


@app.route('/api/admin/job-applications', methods=['GET'])
@check_role(['admin', 'manager'])
@cached_response(ttl=10)
def admin_job_applications():
    """قائمة طلبات التوظيف من بوت سارة."""
    try:
        status = request.args.get('status')
        q = db.table('job_applications').select('*').order('created_at', desc=True).limit(100)
        if status:
            q = q.eq('status', status)
        r = q.execute()
        return jsonify({'applications': r.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/job-applications/<app_id>/status', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('job_app_status_change', 'job_application')
def admin_change_job_status(app_id):
    """تعديل حالة متقدم وظيفة (مثلاً: قبول/رفض/تعيين)."""
    try:
        body = request.get_json() or {}
        new_status = (body.get('status') or '').strip()
        allowed = ['pending', 'screening', 'qualified', 'rejected', 'hired', 'archived']
        if new_status not in allowed:
            return error_response(f'حالة غير صحيحة. المسموح: {allowed}', 400)
        db.table('job_applications').update({
            'status': new_status,
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', app_id).execute()
        return success_response(None, 'تم التحديث')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/job-applications/<app_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('job_app_delete', 'job_application')
def admin_delete_job_application(app_id):
    """حذف طلب توظيف فردي."""
    try:
        db.table('job_applications').delete().eq('id', app_id).execute()
        return success_response(None, 'تم حذف طلب التوظيف بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/job-applications/delete-multiple', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('job_apps_bulk_delete', 'job_application')
def admin_delete_multiple_job_applications():
    """حذف عدة طلبات توظيف."""
    try:
        body = request.get_json() or {}
        app_ids = body.get('ids', [])
        if not app_ids:
            return error_response('يجب تحديد معرفات للحذف', 400)

        db.table('job_applications').delete().in_('id', app_ids).execute()
        return success_response(None, f'تم حذف {len(app_ids)} من طلبات التوظيف بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/client-versions', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_client_versions():
    """مين شايف آخر نسخة ومين لسه على تبويب قديم — للموظفين اللي
    فتحوا النظام في آخر ساعة."""
    try:
        current = asset('/static/js/app/01-config-supabase.js').split('?v=')[-1]
        cutoff = (datetime.utcnow() - timedelta(hours=1)).isoformat()
        rows = db.table('employees').select(
            'id, full_name, role, avatar_color, avatar_url, last_seen_at, client_build, client_build_at'
        ).gte('last_seen_at', cutoff).eq('is_active', True).order(
            'last_seen_at', desc=True).execute().data or []
        out = []
        for r in rows:
            out.append({**r, 'up_to_date': bool(r.get('client_build')) and r['client_build'] == current})
        return success_response({
            'current_build': current,
            'employees': out,
            'up_to_date': sum(1 for x in out if x['up_to_date']),
            'outdated': sum(1 for x in out if not x['up_to_date']),
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/admin/force-refresh', methods=['POST'])
@check_role(['admin'])
@audit_log('force_client_refresh', 'system')
def admin_force_refresh():
    """إجبار كل التبويبات المفتوحة على إعادة التحميل — الأدمن والأونر بس."""
    try:
        now = datetime.utcnow().isoformat()
        db.table('app_settings').upsert({
            'key': 'force_client_refresh',
            'value': {'at': now, 'by': str(request.user_id)},
            'updated_at': now,
            'updated_by': request.user_id,
        }).execute()
        return success_response({'force_at': now}, 'كل الأجهزة المفتوحة هتحدّث خلال دقيقة ✅')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/admin/online-users', methods=['GET'])
@require_auth
@cached_response(ttl=10)
def admin_online_users():
    """الموظفين الفاتحين السيستم في آخر 5 دقايق.

    ⚠️ من غير `@check_role`، كل موظف — مش الأدمن/المدير بس — بيقدر
    يشوف شريط "مين أونلاين". ده قرار متعمد من حسين: عايزها تبان لكل
    الفريق، مش أداة إدارية. بس الإيميل وحالة القفل معلومات إدارية —
    بتترجع للأدمن/المدير/الأونر بس، مش لكل حد بيسأل.
    """
    try:
        privileged = _my_role() in ('admin', 'manager', 'owner')
        cols = 'id, full_name, avatar_color, avatar_url, role, title, level, last_seen_at'
        if privileged:
            cols += ', email, is_locked'
        cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        r = db.table('employees').select(cols).gte(
            'last_seen_at', cutoff).order('last_seen_at', desc=True).execute()
        users = r.data or []
        # Filter out locked + add online status (active in last 2 min)
        now = datetime.utcnow()
        for u in users:
            try:
                ls = datetime.fromisoformat(u['last_seen_at'].replace('Z', '+00:00')).replace(tzinfo=None)
                u['minutes_ago'] = int((now - ls).total_seconds() / 60)
                u['is_active'] = u['minutes_ago'] < 2
            except Exception:
                u['minutes_ago'] = 99
                u['is_active'] = False
        return jsonify({'users': users, 'count': len(users), 'active_count': sum(1 for u in users if u.get('is_active'))})
    except Exception as e:
        return jsonify({'users': [], 'count': 0, 'active_count': 0, 'error': str(e)})


@app.route('/api/ai/coach', methods=['GET'])
@rate_limit('ai_coach', max_per_min=20)
@require_auth
def ai_coach_tip():
    """نصيحة سريعة من AI بناء على بيانات الموظف الحالية (للعبة 3D)."""
    try:
        emp = db.table('employees').select(
            'full_name, level, total_xp, syb_coins, total_deals, total_leads, stamina, title'
        ).eq('id', request.user_id).single().execute().data or {}

        # Get recent activity (last 24h)
        since = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        try:
            recent = db.table('actions_log').select('action, xp_earned').eq(
                'employee_id', request.user_id
            ).gte('created_at', since).execute().data or []
        except Exception:
            recent = []

        deals_today = sum(1 for a in recent if a.get('action') == 'deal_closed')
        msgs_today = sum(1 for a in recent if a.get('action') == 'whatsapp_sent')
        calls_today = sum(1 for a in recent if a.get('action') == 'call_made')

        # Build context for AI
        context = (
            f"اللاعب اسمه {emp.get('full_name','')} لقبه {emp.get('title','')}، "
            f"المستوى {emp.get('level',1)}، عدد الصفقات اليوم {deals_today}، "
            f"رسائل اليوم {msgs_today}، مكالمات اليوم {calls_today}، "
            f"رصيد العملات {emp.get('syb_coins',0)}، إجمالي الصفقات {emp.get('total_deals',0)}."
        )
        prompt = (
            f"{context}\n"
            "اقترح نصيحة قصيرة جداً (سطر واحد، أقل من 70 حرف، عربي) لتحفيز اللاعب أو "
            "تذكيره بحاجة مهمة بناء على أرقامه. لا تكتب مقدمات."
        )

        # Try OpenAI → fallback to canned tip
        tip = ''
        try:
            from ai_client import generate_text
            tip = (generate_text(prompt, max_tokens=80) or '').strip().strip('"').strip("'")
            if len(tip) > 140:
                tip = tip[:140] + '...'
        except Exception as e:
            logger.warning('AI coach failed: %s', e)

        # Fallback tips based on player state
        if not tip:
            tips = []
            if deals_today == 0:
                tips.append('لسه ماقفلتش صفقة اليوم — يلا 💪')
            if msgs_today < 5:
                tips.append('ابعت رسالة WhatsApp جديدة لليدز بتاعك')
            if calls_today < 3:
                tips.append('مكالمة سريعة بترفع XP — جرب الآن')
            if emp.get('stamina', 100) < 30:
                tips.append('طاقتك قليلة — روح غرفة الاستراحة ☕')
            if not tips:
                tips.append(f"أنت في {emp.get('title','نجم')}! استمر 🚀")
            import random as _r
            tip = _r.choice(tips)

        return jsonify({'tip': tip})
    except Exception as e:
        return jsonify({'tip': 'استمر في العمل! 💪', 'error': str(e)}), 200


@app.route('/api/ai/npc-chat', methods=['POST'])
@rate_limit('ai_npc', max_per_min=30)
@require_auth
def ai_npc_chat():
    """محادثة مع زميل افتراضي (NPC) باستخدام OpenAI."""
    try:
        body = request.get_json() or {}
        user_msg = (body.get('message') or '').strip()[:500]
        npc_name = (body.get('npc_name') or 'زميل')[:30]
        if not user_msg:
            return jsonify({'reply': 'إيه عاوز؟ كلمني'}), 200

        prompt = (
            f"أنت {npc_name}، مندوب مبيعات شغّال في شركة AlSaeb CRM. ردك يكون قصير "
            f"(جملة أو اثنين)، عربي عامية مصرية، وشخصيتك ودودة ومتحمسة للشغل. "
            f"الزميل بيقولك: \"{user_msg}\""
        )
        reply = ''
        try:
            from ai_client import generate_text
            reply = (generate_text(prompt, max_tokens=120) or '').strip().strip('"').strip("'")
            if len(reply) > 240:
                reply = reply[:240] + '...'
        except Exception as e:
            logger.warning('NPC chat AI failed: %s', e)

        if not reply:
            replies = [
                'هلا، أنا شغال على ليد جديد 💪',
                'صفقاتك كام النهارده؟',
                'لازم نقفل أكتر صفقات الأسبوع ده',
                'العميل بتاع آخر مكالمة طلع كويس!',
                'تعال نشرب قهوة بعد ما تخلص الليد ده ☕',
            ]
            import random as _r
            reply = _r.choice(replies)

        return jsonify({'reply': reply}), 200
    except Exception as e:
        return jsonify({'reply': 'مش فاهم، قول تاني', 'error': str(e)}), 200


# ==================== ADMIN: EMPLOYEE MANAGEMENT ====================


@app.route('/api/employees/names', methods=['GET'])
@require_auth
@cached_response(ttl=30)
def list_employee_names():
    """قائمة أسماء الموظفين — لكل المستخدمين المسجلين"""
    try:
        result = db.table('employees').select('id, full_name, role').eq('is_active', True).order('full_name').execute()
        return success_response({'employees': result.data or []})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/employees', methods=['GET'])
@check_role(['admin', 'manager'])
def list_employees():
    """كل الموظفين"""
    try:
        result = db.table('employees').select(
            # `is_active` كان مش مرجّع خالص، فالواجهة مكانش عندها طريقة
            # تعرف إن الحساب مقفول — وحساب `test` المقفول كان بيظهر في
            # شريط اختيار الموظفين زي أي مندوب شغّال.
            #
            # ⚠️ ونفس الغلط بالظبط اتكرر مع `is_locked` — وده اللي خلّى
            # **زرار القفل كله ميت**: الواجهة بتقرا `m.is_locked`
            # وبترسم بيه شكل الزرار وبتحسب منه الاتجاه (قفل ولا فتح).
            # الحقل مكانش راجع، يعني `undefined` على طول:
            #   • الأيقونة بتفضل 🔓 حتى لو الموظف مقفول فعلاً
            #   • ومستحيل تفتح حد، لأن الزرار عمره ما بيوصل لحالة «مقفول»
            # الحقل بيتخزّن صح في القاعدة والقفل بيشتغل — بس مفيش حاجة
            # بتوصّل الحالة للواجهة. عمود ناقص في `select` عطّل ميزة كاملة.
            'id, email, full_name, role, level, title, total_xp, syb_coins, '
            'total_deals, total_leads, status, is_active, is_locked, locked_at, '
            'avatar_color, avatar_url, professional_mode, created_at'
        ).order('created_at', desc=True).execute()
        return success_response({'employees': result.data})
    except Exception:
        logger.warning('فشل جلب الموظفين بالحقول الكاملة — رجعنا للحقول الأساسية', exc_info=True)
        result = db.table('employees').select(
            'id, email, full_name, role, level, title, total_xp, syb_coins, '
            'total_deals, total_leads, is_active, is_locked, created_at'
        ).order('created_at', desc=True).execute()
        return success_response({'employees': result.data})


@app.route('/api/admin/employees', methods=['POST'])
@require_accounts_owner
@audit_log('employee_create', target_type='employee')
def create_employee():
    """إنشاء موظف جديد (auth user + employee record)"""
    data = request.json or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    full_name = (data.get('full_name') or '').strip()
    role = data.get('role', 'sales_agent')
    title = data.get('title', '')

    if not email or not password or not full_name:
        return error_response('الإيميل والباسورد والاسم مطلوبين', 400)
    if len(password) < 8:
        return error_response('الباسورد لازم 8 حروف على الأقل', 400)
    # ⚠️ **نفس جدول المنح بتاع التعديل** (`ROLE_GRANTS`).
    #
    # القايمة هنا كانت مكتوبة بالنص ومنفصلة عن اللي في
    # `update_employee` — فأول ما اتزادوا دورين، التعديل قبلهم
    # والإنشاء رفضهم. قايمتين لنفس القاعدة معناها إن وحدة
    # تتحدّث والتانية تفضل ورا، والفرق مايبانش غير لما حد يحاول.
    #
    # والمسار بقى مفتوح للمدير، فالجدول بيمنع كمان إنه ينشئ
    # حساب أدمن من الأول — البوابة اللي بتقفل الترقية ومابتقفلش
    # الإنشاء مش بوابة.
    if role not in VALID_ROLES:
        return error_response('دور غير صالح', 400)
    if role not in ROLE_GRANTS.get(_my_role() or '', set()):
        return error_response(f'صلاحيتك ماتسمحش تنشئ حساب بدور «{role}»', 403)

    # ── Seats limit check (Disabled to allow adding more employees) ──
    # with quiet():
    #     org = db.table('organizations').select('seats_limit').limit(1).execute()
    #     if org.data:
    #         seats_limit = org.data[0].get('seats_limit') or 0
    #         if seats_limit > 0:
    #             current_count = db.table('employees').select('id', count='exact') \
    #                 .eq('is_active', True).execute().count or 0
    #             if current_count >= seats_limit:
    #                 return error_response(
    #                     f'وصلت للحد الأقصى من الموظفين ({seats_limit}). رقّي خطتك لإضافة المزيد.', 403
    #                 )

    # ── 1) حساب الدخول في Supabase Auth (مع التعامل مع إيميل موجود) ──
    user_id = None
    try:
        auth_res = supabase.auth.admin.create_user({
            'email': email,
            'password': password,
            'email_confirm': True,
            'user_metadata': {'full_name': full_name, 'role': role},
        })
        user_id = auth_res.user.id
    except Exception as ce:
        ce_msg = str(ce).lower()
        if 'already' in ce_msg or 'exists' in ce_msg or 'registered' in ce_msg:
            # الإيميل موجود في نظام الدخول — نجيب الـ id ونكمّل بدل ما نفشل
            try:
                lst = supabase.auth.admin.list_users()
                users = lst if isinstance(lst, list) else (getattr(lst, 'users', None) or [])
                for u in users:
                    if (getattr(u, 'email', '') or '').lower() == email:
                        user_id = u.id
                        break
            except Exception:
                logger.debug('عطل مكتوم في app.py:3445', exc_info=True)
            if user_id:
                with quiet():
                    supabase.auth.admin.update_user_by_id(user_id, {'password': password})
            else:
                return error_response('الإيميل مسجّل في نظام الدخول — جرّب إيميل مختلف', 409)
        else:
            return error_response(f'فشل إنشاء حساب الدخول: {ce}', 500)

    # ── 2) حفظ بيانات الموظف (مع fallback لو في عمود ناقص) ──
    # المسمى الافتراضي حسب الدور — «موظف مبيعات» لمحاسب غلط،
    # وبيظهر في كارت الفريق وفي التقارير.
    DEFAULT_TITLES = {
        'owner': 'مالك النظام', 'admin': 'مدير', 'manager': 'مدير فريق',
        'accountant': 'محاسب', 'telesales': 'تيلي سيلز',
        'sales_agent': 'موظف مبيعات',
    }
    full_emp = {
        'id': user_id, 'email': email, 'full_name': full_name, 'role': role,
        'title': title or DEFAULT_TITLES.get(role, 'موظف'),
        'level': 1, 'total_xp': 0, 'current_xp': 0, 'syb_coins': 0,
        'total_deals': 0, 'total_leads': 0, 'avatar_color': '#00e5ff',
        'stamina': 100, 'max_stamina': 100, 'status': 'working',
    }
    try:
        result = db.table('employees').upsert(full_emp).execute()
    except Exception as ie:
        with quiet():
            app.logger.warning(f'employee upsert full failed: {ie} — retry minimal')
        try:
            result = db.table('employees').upsert({
                'id': user_id, 'email': email, 'full_name': full_name, 'role': role,
            }).execute()
        except Exception as ie2:
            return error_response(f'اتعمل حساب الدخول بس فشل حفظ بيانات الموظف: {ie2}', 500)
    return success_response(result.data[0] if result.data else full_emp, 'تم إنشاء الموظف بنجاح ✅', 201)


@app.route('/api/admin/employees/<user_id>', methods=['PATCH'])
@require_auth
@audit_log('employee_update', target_type='employee')
def update_employee(user_id):
    """تعديل بيانات موظف (دور، وضع احترافي، الخ)"""
    try:
        # ⚠️ المسار ده بيغيّر الإيميل وكلمة السر كمان. من غير الفحص
        # ده، المدير كان يقدر يغيّر إيميل الأونر ويسيطر على حسابه —
        # تصعيد صلاحية كامل من شاشة «تعديل موظف» العادية.
        body = request.get_json() or {}

        # ── مين يعدّل مين — طلب حسين (٤ سبتمبر ٢٠٢٦) ──
        #
        # الحسابات بقت لحسين وحده. الفحص القديم (`ROLE_GRANTS` في
        # `_can_manage_employee`) كان بيمنع التصعيد لفوق بس — أي
        # أدمن كان لسه بيقدر يعدّل أي مندوب، وده اللي حوّل دور ريم
        # لـ`admin` بالغلط وخلّاها تشوف ليدز الفريق كله يومين.
        #
        # ⚠️ الفحص بالهوية مش بالدور. عدد الأدمنز بيزيد، والدور
        # نفسه بيتعدّل من نفس الشاشة دي — فحص بالدور معناه إن اللي
        # وصل للشاشة بالغلط يقدر يوسّعها لنفسه.
        #
        # الحقول اللي تحت يقدر أي موظف يظبّطها في **حسابه هو**؛ أي
        # حاجة تانية (دور، إيميل، باسورد، فريق، تاريخ تعيين) تعديل
        # حساب، ومكانها عند حسين.
        _SELF_EDITABLE = {'full_name', 'title', 'job_title', 'phone',
                          'professional_mode'}
        # ⚠️ اتوسّعت للأدمن والمدير (٩ سبتمبر ٢٠٢٦ — طلب حسين).
        # الحدود الحقيقية عند `_can_manage_employee` تحت: المدير
        # مايقدرش يتصرف في أدمن ولا أونر، والأدمن مايقدرش في أونر.
        # و`ROLE_GRANTS` بيمنع أي حد يمنح دور أعلى من بتاعه.
        if not can_manage_accounts(request.user_id):
            if str(user_id) != str(request.user_id):
                return error_response(ACCOUNTS_DENIED_MSG, 403)
            if set(body) - _SELF_EDITABLE:
                return error_response(ACCOUNTS_DENIED_MSG, 403)
        else:
            # ⚠️ مش بس «مسموح له بالشاشة» — لازم كمان يكون مسموح
            # له بالحساب **ده بالذات**. من غير السطرين دول، أي
            # مدير يقدر يعدّل بيانات الأونر (إيميل مثلاً) ويستولي
            # على الحساب — والقفل والمسح محميين والتعديل لأ.
            if str(user_id) != str(request.user_id):
                _denied = _can_manage_employee(user_id, allow_self=True)
                if _denied:
                    return _denied
        allowed = ['role', 'professional_mode', 'title', 'full_name', 'team',
                   'team_id', 'email', 'hire_date', 'phone', 'job_title']
        updates = {k: body[k] for k in allowed if k in body}

        # ⚠️ **مين يقدر يمنح مين** — مش مجرد «الدور من القايمة».
        #
        # المسار ده بقى مفتوح للمدير كمان (حسين طلب إن المدير
        # يتحكّم في الفريق). من غير الجدول ده، أول نتيجة إن أي
        # مدير يقدر يعمل نفسه أدمن — تصعيد صلاحية كامل بطلب واحد.
        #
        # `ROLE_GRANTS` في core.py: المدير بيمنح أدوار التنفيذ بس،
        # والأدمن مايمنحش `owner`، والـowner بيمنح الكل.
        if 'role' in updates:
            if updates['role'] not in VALID_ROLES:
                return error_response('دور غير صالح', 400)
            can_grant = ROLE_GRANTS.get(_my_role() or '', set())
            if updates['role'] not in can_grant:
                return error_response(
                    f'صلاحيتك ماتسمحش تمنح دور «{updates["role"]}»', 403)

        # التاريخ لازم يبقى تاريخ. نص غلط بيتحفظ وبيكسر أي حساب
        # مدة خدمة بعدين، ومكان الاكتشاف بيبقى تقرير مش الحفظ.
        if updates.get('hire_date'):
            try:
                datetime.strptime(str(updates['hire_date'])[:10], '%Y-%m-%d')
            except ValueError:
                return error_response('تاريخ التعيين لازم يكون بصيغة YYYY-MM-DD', 400)
        elif 'hire_date' in updates:
            updates['hire_date'] = None   # مسح التاريخ
        # تحديث كلمة السر في Supabase Auth — لو فشلت نرجّع خطأ واضح مش نجاح كاذب
        if body.get('password'):
            if len(body['password']) < 8:
                return error_response('كلمة السر لازم تكون 8 أحرف على الأقل', 400)
            try:
                supabase.auth.admin.update_user_by_id(user_id, {'password': body['password']})
            except Exception as e:
                return error_response(f'فشل تغيير كلمة السر: {e}', 500)
        # تحديث الإيميل في Supabase Auth
        if body.get('email'):
            try:
                supabase.auth.admin.update_user_by_id(user_id, {'email': body['email']})
            except Exception as e:
                return error_response(f'فشل تغيير الإيميل: {e}', 500)
        if not updates:
            if body.get('password'):
                return success_response({}, 'تم تعديل كلمة السر ✅')
            return error_response('لا توجد بيانات للتحديث', 400)
        result = db.table('employees').update(updates).eq('id', user_id).execute()
        # الدور متكاشش ٦٠ ثانية في `core._role_of` — من غير السطر ده
        # الترقية/التخفيض بياخدوا لحد دقيقة عشان يسروا.
        if 'role' in updates:
            invalidate_role_cache(user_id)
        return success_response(result.data[0] if result.data else {}, 'تم تعديل الموظف ✅')
    except Exception as e:
        return error_response(f"Employee Update Error: {str(e)}", 500)


def _can_manage_employee(target_id, allow_self=False):
    """هل صاحب الطلب مسموح له يقفل/يمسح/يعدّل الموظف ده؟

    ⚠️ **الحماية دي مالهاش بديل.** المدير بقى يقدر يقفل ويمسح
    (طلب صريح: المدير والأدمن والأونر يعملوا كل حاجة). من غير
    الفحص ده، أول نتيجة إن **المدير يقفل الأونر** — يعني موظف
    يقدر يقفل صاحب النظام بره نظامه بضغطة زرار، وميعرفش يرجع
    غير من قاعدة البيانات مباشرة.

    نفس جدول `ROLE_GRANTS` اللي بيحكم منح الأدوار بيحكم هنا:
    ماتقدرش تتصرف في حد دوره أعلى من اللي انت أصلاً بتقدر تمنحه.
      • الأونر  → الكل
      • الأدمن  → الكل ما عدا الأونر
      • المدير  → المندوب والتيلي سيلز والمحاسب بس
    بيرجّع None لو مسموح، أو رد الخطأ الجاهز لو ممنوع.
    """
    if str(target_id) == str(request.user_id):
        # التعديل على النفس مسموح (تغيير اسمك مثلاً)، لكن القفل
        # والمسح لأ — عشان محدش يقفل نفسه بره النظام بالغلط.
        return None if allow_self else error_response(
            'مش ممكن تعمل كده على حسابك انت', 400)
    my_role = _my_role() or ''
    # ⚠️ باب حسين. `is_accounts_owner` بيتحقق بالإيميل **أو** الدور،
    # والغرض المكتوب منه إن صاحب النظام مايتقفلش أبدًا حتى لو دوره
    # اتغيّر بالغلط — وده حصل فعلاً مع ريم.
    #
    # من غير السطر ده الضمانة دي نصّ ضمانة: هو بيعدّي البوابة
    # (`can_manage_accounts`) وبعدين يتقفل هنا لأن `ROLE_GRANTS`
    # بتتقرا من الدور المكسور. يعني بالظبط السيناريو اللي الباب
    # اتعمل عشانه.
    if is_accounts_owner(request.user_id):
        my_role = 'owner'
    can_grant = ROLE_GRANTS.get(my_role, set())

    # ⚠️ **الحارس ده كان بيفشل مفتوح** — وده أخطر شكل ممكن لباج
    # في دالة صلاحيات.
    #
    # الشكل القديم كان:
    #
    #     with quiet('جلب دور الموظف الهدف', level='debug'):
    #         row = db.table('employees')...
    #         if target_role not in can_grant:
    #             return error_response(...)
    #     return None
    #
    # و`quiet` **بيبلع الاستثناء** (شوف core.py) — فأي عطل في
    # القراءة (الداتابيز واقعة، شكل رد مختلف، صف ناقص) بيخلّي
    # الـ`return` جوّه الكتلة ما يتنفّذش أبدًا، والتنفيذ بيكمل
    # لـ`return None` — يعني **مسموح**.
    #
    # النتيجة العملية: لحظة عطل واحدة في القاعدة = المدير يقدر
    # يقفل الأونر. الحارس اللي شغله الوحيد يمنع ده بالظبط.
    #
    # الفحص ده بيتفرض دلوقتي على أدمن ومدير كمان (فتح ٩ سبتمبر)،
    # فالفشل المفتوح بقى أوسع بكتير من الأول.
    #
    # القاعدة: **الفشل هنا بيقفل مش بيفتح.** لو مش عارفين دور
    # الحساب الهدف، الرد «لأ». أسوأ حاجة في ده إن الأدمن يستنى
    # دقيقة وقت عطل — والعكس إن حساب يتقفل بره النظام.
    try:
        row = db.table('employees').select('role, full_name').eq(
            'id', target_id).limit(1).execute().data
    except Exception:
        logger.warning('فشل جلب دور الموظف الهدف — الفعل اتمنع',
                       exc_info=True)
        return error_response(
            'مقدرناش نتأكد من صلاحيتك على الحساب ده — جرّب تاني', 503)

    # ⚠️ الرد ممكن يبقى قايمة أو كائن حسب العميل. الشكل القديم كان
    # `row[0]` على طول — وده بيرمي على الكائن، والرمية كانت بتتبلع.
    if isinstance(row, dict):
        row = [row]
    if not row:
        return error_response('الموظف مش موجود', 404)
    target_role = (row[0] or {}).get('role') or ''
    if target_role not in can_grant:
        return error_response(
            f'صلاحيتك ماتسمحش تتصرف في حساب دوره «{target_role}»', 403)
    return None


@app.route('/api/admin/employees/<user_id>/lock', methods=['POST'])
@require_accounts_owner
@audit_log('employee_locked', 'employee')
def lock_employee(user_id):
    """قفل الموظف — يمنعه من تسجيل الدخول."""
    try:
        denied = _can_manage_employee(user_id)
        if denied:
            return denied
        body = request.get_json(silent=True) or {}
        reason = (body.get('reason') or '').strip()[:200] or 'تم القفل بواسطة الأدمن'
        db.table('employees').update({
            'is_locked': True,
            'locked_at': datetime.utcnow().isoformat(),
            'locked_reason': reason,
        }).eq('id', user_id).execute()
        _invalidate_lock_cache(user_id)
        return success_response(None, 'تم قفل الموظف')
    except Exception as e:
        return error_response(f'فشل القفل: {str(e)}', 500)


@app.route('/api/admin/employees/<user_id>/unlock', methods=['POST'])
@require_accounts_owner
@audit_log('employee_unlocked', 'employee')
def unlock_employee(user_id):
    """فتح القفل — يسمح للموظف بتسجيل الدخول مرة أخرى."""
    try:
        denied = _can_manage_employee(user_id)
        if denied:
            return denied
        db.table('employees').update({
            'is_locked': False,
            'locked_at': None,
            'locked_reason': None,
        }).eq('id', user_id).execute()
        _invalidate_lock_cache(user_id)
        return success_response(None, 'تم فتح القفل')
    except Exception as e:
        return error_response(f'فشل الفتح: {str(e)}', 500)


@app.route('/api/admin/employees/<user_id>', methods=['DELETE'])
@require_accounts_owner
@audit_log('employee_delete', target_type='employee')
def delete_employee(user_id):
    """حذف موظف (auth + employee record)"""
    if user_id == request.user_id:
        return error_response('مش ممكن تحذف نفسك', 400)
    # ⚠️ نفس حماية القفل — المدير مايقدرش يمسح أدمن ولا أونر.
    denied = _can_manage_employee(user_id)
    if denied:
        return denied
    try:
        # حذف كل السجلات المرتبطة بالموظف — شامل كل الجداول
        emp_id_tables = [
            'employee_purchases', 'user_badges', 'actions_log',
            'attendance', 'positions', 'high_fives',
            'competition_participants', 'daily_highlights',
            'rate_limit_log', 'quests', 'activity_feed',
            'admin_audit_log', 'story_progress', 'break_room_sessions',
            'lead_status_history', 'whatsapp_messages',
            'squad_members', 'cosmetics_inventory',
            # ⚠️ دول كانوا ناقصين وبيمنعوا الحذف (FK بـNO ACTION):
            # الموظف اللي عنده ملاحظات أو صف في لوحة الشرف كان حذفه
            # بيفشل بـ«خطأ في الحذف». (الحساب الجديد الفاضي كان بينحذف
            # عادي، فالعطلة بانت على الحسابات الحقيقية بس.)
            'lead_notes', 'leaderboard',
        ]
        for tbl in emp_id_tables:
            with quiet():
                db.table(tbl).delete().eq('employee_id', user_id).execute()
        # جداول بمفتاح مختلف عن employee_id
        alt_key_deletes = [
            ('high_fives', 'target_id'),
            ('high_fives', 'from_user'),
            ('high_fives', 'to_user'),
            ('admin_audit_log', 'admin_id'),
            ('hot_lead_events', 'spawned_by'),
            ('hot_lead_events', 'claimed_by'),
            ('power_hours', 'started_by'),
            ('daily_highlights', 'generated_by'),
            ('competitions', 'winner_emp_id'),
            ('squads', 'manager_id'),
            ('ceo_visits', 'created_by'),
            ('workflow_rules', 'created_by'),
            ('player_settings', 'user_id'),
            ('employee_permissions', 'user_id'),
        ]
        for tbl, col in alt_key_deletes:
            with quiet():
                db.table(tbl).delete().eq(col, user_id).execute()
        # فك ربط الليدز + locks
        with quiet():
            db.table('leads').update({'assigned_to': None}).eq('assigned_to', user_id).execute()
        with quiet():
            db.table('leads').update({'locked_by': None, 'locked_at': None}).eq('locked_by', user_id).execute()
        # listings/transactions agent references (SET NULL)
        for tbl in ['listings', 'transactions', 'owner_contacts', 'viewing_requests', 'change_requests']:
            with quiet():
                db.table(tbl).update({'agent_id': None}).eq('agent_id', user_id).execute()
        # محتوى بينسب للموظف (حملات/قوالب/فرق) — نصفّر المُنشئ عشان
        # نحافظ على المحتوى بدل ما نمسحه. الأعمدة دي nullable، والـFK
        # كان NO ACTION فبيمنع الحذف من غير التصفير ده.
        for tbl, col in [('ad_campaigns', 'created_by'),
                         ('message_templates', 'created_by'),
                         ('teams', 'manager_id')]:
            with quiet():
                db.table(tbl).update({col: None}).eq(col, user_id).execute()

        db.table('employees').delete().eq('id', user_id).execute()
        with quiet():
            supabase.auth.admin.delete_user(user_id)
        return success_response(None, 'تم حذف الموظف')
    except Exception as e:
        return error_response(f'خطأ في الحذف: {str(e)}', 500)


# ==================== PUSH NOTIFICATIONS ====================


@app.route('/api/push/subscribe', methods=['POST'])
@require_auth
def push_subscribe():
    """سجّل اشتراك Push Notification لجهاز الموظف."""
    try:
        body = request.get_json() or {}
        platform = body.get('platform', 'web')
        if platform not in ('web', 'android', 'ios'):
            return error_response('منصة غير مدعومة', 400)

        if platform in ('android', 'ios'):
            device_token = body.get('device_token')
            if not device_token:
                return error_response('device_token مطلوب للهواتف', 400)
            # Upsert — لو التوكن موجود قبل كده للموظف، متضيفوش تاني
            existing = db.table('push_subscriptions').select('id').eq(
                'employee_id', request.user_id).eq('device_token', device_token).execute()
            if not existing.data:
                db.table('push_subscriptions').insert({
                    'employee_id': request.user_id,
                    'platform': platform,
                    'device_token': device_token,
                    'subscription': None
                }).execute()
        else:  # Web Push
            subscription = body.get('subscription')
            if not subscription:
                return error_response('subscription مطلوب للويب', 400)
            sub_str = json.dumps(subscription) if isinstance(subscription, dict) else subscription
            existing = db.table('push_subscriptions').select('id').eq(
                'employee_id', request.user_id).eq('subscription', sub_str).execute()
            if not existing.data:
                db.table('push_subscriptions').insert({
                    'employee_id': request.user_id,
                    'platform': 'web',
                    'subscription': sub_str,
                }).execute()
        return success_response(None, 'تم تسجيل الإشعارات بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/push/unsubscribe', methods=['POST'])
@require_auth
def push_unsubscribe():
    """إلغاء اشتراك Push لجهاز محدد أو كل الأجهزة."""
    try:
        body = request.get_json(silent=True) or {}
        device_token = body.get('device_token')
        subscription = body.get('subscription')

        query = db.table('push_subscriptions').delete().eq('employee_id', request.user_id)
        if device_token:
            query = query.eq('device_token', device_token)
        elif subscription:
            sub_str = json.dumps(subscription) if isinstance(subscription, dict) else subscription
            query = query.eq('subscription', sub_str)

        query.execute()
        return success_response(None, 'تم إلغاء الإشعارات بنجاح')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/debug-sentry', methods=['GET'])
@require_auth
def trigger_error():
    """مخصص لاختبار ربط Sentry وتتبع الأخطاء الفوري."""
    try:
        emp = db.table('employees').select('role, full_name').eq('id', request.user_id).single().execute().data
        if not emp or emp.get('role') != 'admin':
            return error_response('غير مصرح لك بتشغيل هذا الفحص', 403)

        if _sentry_enabled:
            import sentry_sdk
            sentry_sdk.set_user({"id": request.user_id, "username": emp.get('full_name')})
            sentry_sdk.set_tag("debug_sentry", "true")
    except Exception as e:
        return error_response(str(e), 500)

    # Trigger an error and capture it in Sentry — يرجّع 200 عشان ما يبقاش false 500
    try:
        _ = 1 / 0
    except ZeroDivisionError as _e:
        if _sentry_enabled:
            import sentry_sdk
            sentry_sdk.capture_exception(_e)
    return success_response(
        {'sentry_enabled': _sentry_enabled, 'triggered': 'ZeroDivisionError'},
        'تم إرسال خطأ تجريبي إلى Sentry ✅' if _sentry_enabled else 'Sentry غير مفعّل — مفيش حاجة اتبعتت'
    )


# ==================== TEMPLATES ====================

@app.route('/api/templates', methods=['GET'])
@require_auth
def get_templates():
    """جيب قوالب الرسايل"""
    category = request.args.get('category')
    language = request.args.get('language')

    query = db.table('message_templates').select('*').eq('is_active', True)

    if category:
        query = query.eq('category', category)
    if language:
        query = query.eq('language', language)

    result = query.order('times_used', desc=True).execute()
    return jsonify({'templates': result.data})


# ==================== AI HINTS ====================

@app.route('/api/ai/hint', methods=['POST'])
@rate_limit('ai_hint', max_per_min=20)
def get_ai_hint():
    """
    طلب تحليل من الـ AI.
    بيروح لـ OpenAI لو في OPENAI_API_KEY,
    ولو مفيش، heuristic fallback.
    """
    data = request.json or {}
    lead_id = data.get('lead_id')
    if not lead_id:
        return error_response('lead_id required')

    try:
        lead = db.table('leads').select(
            '*, projects(name)'
        ).eq('id', lead_id).single().execute()
        if not lead.data:
            return error_response('Lead not found', 404)

        # ⚠️ كان بيقرا `whatsapp_messages` **بس** — ١٧٪ من الكلام
        # المتاح عن العميل. محادثة البوت (٢٤١ صف) وملاحظات المناديب
        # (٣٠٤ صف) وبوابة الواتساب (١٩٤ صف) مكانوش بيوصلوا للموديل
        # خالص، فالتحليل كان بيطلع من ربع الصورة.
        msgs = ai_client.gather_lead_context(db, lead.data)

        hint = ai_client.analyze_lead(lead.data, msgs)

        # حدث score على الليد لو الـ AI اقترح واحد
        if isinstance(hint.get('lead_score'), int | float):
            db.table('leads').update({
                'lead_score':       int(hint['lead_score']),
                'ai_summary':       hint.get('suggestion'),
                'score_updated_at': datetime.utcnow().isoformat(),
            }).eq('id', lead_id).execute()

        # 🎮 XP لاستخدام الـ AI
        xp_config = XP_CONFIG['ai_hint_used']
        db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp':          xp_config['xp'],
            'p_coins':       xp_config['coins'],
            'p_reason':      'استخدام تلميح AI',
            'p_ref_type':    'action',
        }).execute()

        return success_response({'hint': hint})
    except Exception as e:
        return error_response(f"AI Hint Error: {str(e)}", 500)


@app.route('/api/admin/leads/score-batch', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('batch_lead_scoring')
def batch_lead_scoring():
    """
    Score unscored leads using heuristic rules (fast, no AI API needed).
    Factors: status progression, contact_count, recency, campaign quality.
    """
    try:
        leads = db.table('leads').select(
            'id, status, contact_count, created_at, updated_at, quality'
        ).is_('lead_score', 'null').eq('is_active', True).limit(200).execute()

        scored = 0
        for lead in (leads.data or []):
            score = _calculate_lead_score(lead)
            db.table('leads').update({
                'lead_score': score,
                'score_updated_at': datetime.utcnow().isoformat(),
            }).eq('id', lead['id']).execute()
            scored += 1

        return success_response({'scored': scored}, f'تم تقييم {scored} ليد')
    except Exception as e:
        return error_response(f"Scoring Error: {str(e)}", 500)


def _calculate_lead_score(lead: dict) -> int:
    """Heuristic lead score 0-100 based on engagement signals."""
    score = 30  # base

    # Status progression bonus
    status_scores = {
        'new': 0, 'contacted': 10, 'interested': 25,
        'meeting_set': 40, 'negotiation': 55,
        'closed_won': 95, 'closed_lost': 5,
    }
    score += status_scores.get(lead.get('status', 'new'), 0)

    # Contact frequency
    contacts = lead.get('contact_count') or 0
    if contacts >= 5:
        score += 15
    elif contacts >= 2:
        score += 8

    # Recency (how recently was the lead updated)
    try:
        updated = datetime.fromisoformat(lead['updated_at'].replace('Z', '+00:00'))
        days_ago = (datetime.now(updated.tzinfo) - updated).days
        if days_ago <= 1:
            score += 10
        elif days_ago <= 7:
            score += 5
        elif days_ago > 30:
            score -= 15
    except Exception:
        logger.debug('عطل مكتوم في app.py:3828', exc_info=True)

    # Quality bonus
    quality = lead.get('quality', '')
    if quality == 'hot':
        score += 10
    elif quality == 'warm':
        score += 5
    elif quality == 'cold':
        score -= 10

    return max(0, min(100, score))


@app.route('/api/analytics/lead-scores', methods=['GET'])
@check_role(['admin', 'manager'])
def get_lead_score_distribution():
    """Distribution of lead scores for analytics."""
    try:
        leads = db.table('leads').select(
            'lead_score, status'
        ).eq('is_active', True).not_.is_('lead_score', 'null').execute()

        buckets = {'0-20': 0, '21-40': 0, '41-60': 0, '61-80': 0, '81-100': 0}
        for lead in (leads.data or []):
            s = lead.get('lead_score', 0)
            if s <= 20:
                buckets['0-20'] += 1
            elif s <= 40:
                buckets['21-40'] += 1
            elif s <= 60:
                buckets['41-60'] += 1
            elif s <= 80:
                buckets['61-80'] += 1
            else:
                buckets['81-100'] += 1

        return success_response({
            'distribution': buckets,
            'total_scored': len(leads.data or []),
        })
    except Exception as e:
        return error_response(str(e), 500)


# ==================== ADMIN: IMPORT ====================

@app.route('/api/admin/import', methods=['POST'])
@check_role(['admin'])
@rate_limit('admin_import', max_per_min=5)
@audit_log('import_leads', 'leads')
def import_leads():
    """استيراد ليدز من ملف إكسل (Admin فقط).

    بيستخدم نفس منطق import_leads.py: قراءة + تنظيف أرقام + dedupe،
    وبعدين إدخال على Supabase بعميل الـ service key بتاع السيرفر.
    Optional form fields: ad_campaign_id, utm_source, utm_medium, utm_campaign.
    """
    import tempfile

    import import_leads as importer

    if 'file' not in request.files:
        return error_response('No file provided', 400)

    file = request.files['file']
    if not file.filename:
        return error_response('Empty filename', 400)

    fname = file.filename.lower()
    if not (fname.endswith('.xlsx') or fname.endswith('.xlsm')):
        return error_response('Only .xlsx/.xlsm files are supported', 400)

    # احفظ الملف مؤقتاً (openpyxl محتاج مسار/file-like؛ نستخدم temp file آمن)
    suffix = '.xlsx' if fname.endswith('.xlsx') else '.xlsm'
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            file.save(tmp.name)
            tmp_path = tmp.name

        leads, skipped, duplicates = importer.read_excel(tmp_path)

        if not leads:
            return error_response(
                f'No valid leads found (skipped={skipped}, duplicates={duplicates})', 422
            )

        projects = {lead['project'] for lead in leads if lead['project']}

        # tags اختيارية لربط الليدز بحملة إعلانية
        ad_tags = {
            'ad_campaign_id': request.form.get('ad_campaign_id'),
            'utm_source': request.form.get('utm_source'),
            'utm_medium': request.form.get('utm_medium'),
            'utm_campaign': request.form.get('utm_campaign'),
        }
        if not any(ad_tags.values()):
            ad_tags = None

        # ⚠️ كان `supabase` — الاستيراد كان بيكتب في السحابي
        result = importer.insert_with_client(
            db, leads, projects, ad_tags=ad_tags, quiet=True
        )

        return success_response({
            'filename': file.filename,
            'parsed': len(leads),
            'inserted': result['inserted'],
            'projects': result['projects'],
            'skipped_no_phone': skipped,
            'duplicates_in_file': duplicates,
            'batch_errors': result['errors'],
        }, message='تم استيراد الليدز بنجاح')
    except Exception as e:
        logger.error('Lead import failed: %s', e)
        return error_response(f'Import failed: {e}', 500)
    finally:
        if tmp_path:
            with contextlib.suppress(OSError):
                os.remove(tmp_path)


@app.route('/api/admin/import/numbers', methods=['POST'])
@check_role(['admin'])
@rate_limit('import_numbers', max_per_min=5)
@audit_log('import_numbers', 'leads')
def import_numbers_excel():
    """رفع أرقام واتساب من ملف Excel (Admin) — للتواصل الجماعي.

    قارئ مرن: يكتشف عمود الأرقام تلقائياً (مايهموش الترتيب)، ويعمل dedupe
    مع الأرقام الموجودة بالفعل في الـ CRM فمايضيفش رقم مرتين. مناسب لملف
    فيه عمود أرقام بس أو أرقام + أسماء.
    """
    import tempfile

    import import_leads as importer

    if 'file' not in request.files:
        return error_response('No file provided', 400)
    file = request.files['file']
    if not file.filename:
        return error_response('Empty filename', 400)
    fname = file.filename.lower()
    if not (fname.endswith('.xlsx') or fname.endswith('.xlsm')):
        return error_response('Only .xlsx/.xlsm files are supported', 400)

    suffix = '.xlsx' if fname.endswith('.xlsx') else '.xlsm'
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            file.save(tmp.name)
            tmp_path = tmp.name

        leads, skipped, dupes_in_file = importer.read_excel_numbers(tmp_path)
        if not leads:
            return error_response(
                f'مفيش أرقام صالحة (skipped={skipped}, duplicates={dupes_in_file})', 422
            )

        # dedupe مع الأرقام الموجودة بالفعل في الـ CRM
        incoming = [ld['phone_clean'] for ld in leads]
        existing = set()
        for i in range(0, len(incoming), 300):
            chunk = incoming[i:i + 300]
            with quiet():
                rows = db.table('leads').select('phone_clean').in_(
                    'phone_clean', chunk
                ).execute().data or []
                existing.update(r.get('phone_clean') for r in rows if r.get('phone_clean'))

        fresh = [ld for ld in leads if ld['phone_clean'] not in existing]
        already = len(leads) - len(fresh)

        inserted = 0
        if fresh:
            # ⚠️ كان `supabase` — يعني الليدز المستوردة من إكسيل كانت
            # بتتكتب في Supabase السحابي بدل قاعدة البيانات المحلية.
            result = importer.insert_with_client(db, fresh, set(), quiet=True)
            inserted = result['inserted']

        return success_response({
            'filename': file.filename,
            'parsed': len(leads),
            'inserted': inserted,
            'already_in_crm': already,
            'skipped_no_phone': skipped,
            'duplicates_in_file': dupes_in_file,
        }, message=f'تم رفع {inserted} رقم جديد للـ CRM')
    except Exception as e:
        logger.error('Numbers import failed: %s', e)
        return error_response(f'Import failed: {e}', 500)
    finally:
        if tmp_path:
            with contextlib.suppress(OSError):
                os.remove(tmp_path)


# ==================== ADMIN: DASHBOARD (Advanced) ====================

@app.route('/api/me/summary', methods=['GET'])
@require_auth
def my_summary():
    """ملخّص شخصي للموظف: ليدزه حسب الحالة + صفقاته + XP + حضوره النهاردة."""
    uid = request.user_id
    try:
        leads = db.table('leads').select('status').eq('assigned_to', uid).eq('is_active', True).execute()
        pipeline = {}
        for l in (leads.data or []):
            s = l.get('status') or 'new'
            pipeline[s] = pipeline.get(s, 0) + 1
        me = db.table('employees').select('full_name, level, total_xp, total_deals').eq('id', uid).single().execute()
        today = datetime.utcnow().strftime('%Y-%m-%d')
        att = db.table('attendance').select('status, check_in, check_out').eq('employee_id', uid).eq('date', today).execute()
        att_rec = (att.data or [None])[0]
        return success_response({
            'pipeline': pipeline,
            'total_leads': sum(pipeline.values()),
            'won': pipeline.get('closed_won', 0),
            'me': me.data or {},
            'attendance': att_rec,
        })
    except Exception as e:
        return error_response(str(e), 500)


# ══════════════════════════════════════════════════════════════════
#  شغل النهاردة — «إيه اللي عليا؟»
# ══════════════════════════════════════════════════════════════════
#
#  ⚠️ اللي كان ناقص مش بيانات — **ترتيب أولويات**.
#
#  `/api/me/summary` بيرجّع عدّادات: كام ليد جديد، كام تواصل، كام
#  ميتنج. ده **تقرير** عن اللي فات، مش **قايمة شغل** للنهاردة.
#  المندوب بيفتح البرنامج الصبح ويلاقي أرقام، وهو اللي لازم يقرر
#  يبدأ منين — وده أصعب قرار في اليوم وأكترهم اللي بيتأجّل.
#
#  المسار ده بيرجّع تلات دلاء مرتّبة بالإلحاح، وكلها من أعمدة
#  موجودة أصلاً (مفيش هجرة ولا جدول جديد):
#
#    ١. `urgent`  — مؤقّت المتابعة خلص أو باقي له أقل من ٢٤ ساعة.
#                   دول اللي `followup-sweep` هيسحبهم فعليًا.
#    ٢. `untouched` — ليدز اتعيّنت وماتكلمناش معاها ولا مرة.
#                   (`contact_count = 0`) — أسرع مكسب في اليوم.
#    ٣. `stale`   — شغّالة بس عدّى عليها ٣ أيام من غير أي تحديث.
#
#  السقف ٢٠ لكل دلو **عن قصد**: قايمة أطول من كده بترجع تبقى
#  نفس المشكلة اللي بنحلها. العدد الكلي بيترجع جنبها عشان الموظف
#  يعرف إن فيه أكتر.
_TODAY_BUCKET_LIMIT = 20

# الحالات اللي لسه «شغّالة» — المقفولة مالهاش لازمة في قايمة شغل.
_TODAY_OPEN_STATUSES = ['new', 'contacted', 'interested',
                        'meeting_set', 'negotiation', 'no_answer']

# الأعمدة اللي الواجهة بتعرضها في الكارت. مقصودة ومحدودة: الرد ده
# بيتطلب أول ما الشاشة تفتح، فمابنجيبش ٥٧ عمود عشان نعرض ٤.
_TODAY_COLS = ('id, name, phone, status, contact_count, '
               'followup_deadline, updated_at, assigned_at')


@app.route('/api/me/today', methods=['GET'])
@require_auth
def my_today():
    """قايمة شغل النهاردة للموظف — مرتّبة بالإلحاح مش بالتاريخ."""
    uid = request.user_id
    now = datetime.utcnow()
    try:
        # ── ١. عاجل: المؤقّت خلص أو قرب يخلص ──
        soon_iso = (now + timedelta(hours=24)).isoformat()
        urgent = db.table('leads').select(_TODAY_COLS).eq(
            'assigned_to', uid).eq('is_active', True).not_.is_(
            'followup_deadline', 'null').lt(
            'followup_deadline', soon_iso).order(
            'followup_deadline').limit(_TODAY_BUCKET_LIMIT).execute()

        # ── ٢. ماتكلمناش معاهم ──
        untouched = db.table('leads').select(_TODAY_COLS).eq(
            'assigned_to', uid).eq('is_active', True).eq(
            'status', 'new').eq('contact_count', 0).order(
            'assigned_at', desc=True).limit(_TODAY_BUCKET_LIMIT).execute()

        # ── ٣. راكد: ٣ أيام من غير تحديث ──
        stale_before = (now - timedelta(days=3)).isoformat()
        stale = db.table('leads').select(_TODAY_COLS).eq(
            'assigned_to', uid).eq('is_active', True).in_(
            'status', _TODAY_OPEN_STATUSES).lt(
            'updated_at', stale_before).order(
            'updated_at').limit(_TODAY_BUCKET_LIMIT).execute()

        # ⚠️ الليد الواحد ممكن يقع في أكتر من دلو (جديد + راكد مثلاً).
        # التكرار بيخلي القايمة تكدب في العدد وتضيّع وقت الموظف على
        # نفس الاسم مرتين. الأولوية للدلو الأعلى إلحاحًا.
        seen = set()
        buckets = {}
        for key, res in (('urgent', urgent), ('untouched', untouched),
                         ('stale', stale)):
            rows = []
            for row in (res.data or []):
                rid = row.get('id')
                if rid in seen:
                    continue
                seen.add(rid)
                rows.append(row)
            buckets[key] = rows

        total = sum(len(v) for v in buckets.values())
        return success_response({
            'urgent':    buckets['urgent'],
            'untouched': buckets['untouched'],
            'stale':     buckets['stale'],
            'total':     total,
            'limit':     _TODAY_BUCKET_LIMIT,
            'generated_at': now.isoformat(),
        })
    except Exception as e:
        logger.warning('فشل بناء قايمة النهاردة: %s', e, exc_info=True)
        return error_response(str(e), 500)


@app.route('/api/admin/dashboard/stats', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_stats_advanced():
    """
    Complex Admin Analytics including conversion funnel and performance trends.
    This query is designed to be heavy but highly detailed for a CEO level overview.
    """
    try:
        # 1. Pipeline Overview
        #  `get_pipeline_stats` بيرجّع **الكل** (`is_active` بس). والتقسيمة
        #  «مسحوب / أرشيف» ليها دالتين موجودين في السكيما ومحدش كان بينده
        #  عليهم — فالداشبورد كان بيقول ١٠,٤٨٣ من غير ما يوضّح إن ٥ منهم
        #  بس عند مناديب. الرقمين لازم يتعرضوا مع بعض مش واحد بدل التاني.
        counts = db.rpc('get_pipeline_stats').execute()
        assigned_n, pool_n = None, None
        with quiet():
            assigned_n = db.rpc('get_assigned_count').execute().data
        with quiet():
            pool_n = db.rpc('get_pool_count').execute().data

        # 2. Daily Performance (Last 7 days)
        today = datetime.utcnow().date()
        week_ago = (today - timedelta(days=7)).isoformat()

        deals_trend = db.table('actions_log') \
            .select('created_at, action') \
            .eq('action', 'deal_closed') \
            .gte('created_at', week_ago) \
            .execute()

        # 3. Top Performers (XP Based)
        top_hunters = db.table('employees') \
            .select('full_name, level, total_xp, total_deals') \
            .eq('role', 'sales_agent') \
            .order('total_xp', desc=True) \
            .limit(5) \
            .execute()

        # عدد الفريق الحقيقي. الواجهة كانت بتعرض `hunters.length` تحت
        # عنوان «فريق نشط» — و`top_hunters` محدودة بـ٥، فالرقم كان
        # بيقول ٥ دايماً مهما كان الفريق ١٣ أو ١٧. مقياس ثابت بيدّعي
        # إنه بيقيس حاجة.
        team_active = 0
        with quiet():
            _t = db.table('employees').select('id', count='exact').eq(
                'role', 'sales_agent').eq('is_active', True).limit(1).execute()
            team_active = _t.count or 0

        # 4. Lead Efficiency (Conversion Rate)
        # Logic: (Deals Won / Total Contacted Leads) * 100
        # We perform these calculations on the backend to keep the Flutter UI light

        # 5. Conversion Funnel
        funnel_order = ['new', 'contacted', 'interested', 'meeting_set', 'negotiation', 'closed_won', 'closed_lost']
        funnel = {}
        for row in (counts.data or []):
            funnel[row['status']] = row['count']

        # 6. Campaign Performance
        try:
            campaigns = db.table('projects').select('id, name').eq('is_active', True).execute()
            campaign_stats = []
            for c in (campaigns.data or [])[:10]:
                # لوحة التحكم بتعرض الكل — الحملة جابت الليد سواء
                # اتوزّع ولا لسه في الأرشيف، والصرف اتصرف عليه.
                # `is_active` بس عشان النسخ المدموجة ماتتعدّش مرتين.
                cstat = db.table('leads').select('status', count='exact').eq(
                    'project_id', c['id']).eq('is_active', True).execute()
                won = db.table('leads').select('id', count='exact').eq(
                    'project_id', c['id']).eq('is_active', True).eq(
                    'status', 'closed_won').execute()
                total = cstat.count or 0
                won_c = won.count or 0
                campaign_stats.append({
                    'name': c['name'],
                    'total': total,
                    'won': won_c,
                    'rate': round(won_c / total * 100, 1) if total > 0 else 0,
                })
        except Exception:
            campaign_stats = []

        # 7. Agent Activity (last 7 days)
        try:
            actions_7d = db.table('actions_log').select(
                'employee_id, action, created_at'
            ).gte('created_at', week_ago).execute()
            action_counts = {}
            for a in (actions_7d.data or []):
                act = a.get('action', 'other')
                action_counts[act] = action_counts.get(act, 0) + 1
        except Exception:
            action_counts = {}

        return success_response({
            'pipeline': counts.data,
            'assigned_count': assigned_n,
            'pool_count': pool_n,
            'team_active': team_active,
            'trends': deals_trend.data,
            'leaderboard_mini': top_hunters.data,
            'funnel': [{'status': s, 'count': funnel.get(s, 0)} for s in funnel_order],
            'campaigns': campaign_stats,
            'action_breakdown': action_counts,
            'summary': {
                'total_xp_pool': sum(h.get('total_xp', 0) for h in (top_hunters.data or [])),
                'total_leads': sum(funnel.values()),
                'total_won': funnel.get('closed_won', 0),
                'conversion_rate': round(funnel.get('closed_won', 0) / max(1, sum(funnel.values())) * 100, 1),
            }
        })
    except Exception as e:
        return error_response(f"Analytics Engine Error: {str(e)}", 500)


# ==================== SECURITY HELPERS ====================



# ==================== LEAD LOCKING ====================

@app.route('/api/leads/<lead_id>/lock', methods=['POST'])
@rate_limit('lead_lock', max_per_min=60)
def lock_lead(lead_id):
    """احجز ليد عشان محدش تاني يفتحه في نفس الوقت."""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    data = request.json or {}
    minutes = int(data.get('duration_minutes', 15))
    try:
        result = db.rpc('acquire_lead_lock', {
            'p_lead_id':          lead_id,
            'p_employee_id':      request.user_id,
            'p_duration_minutes': minutes,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            status = 409 if payload['error'] == 'already_locked' else 400
            return error_response(payload, status)

        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'lead_locked',
            'details':     payload,
        }).execute()
        return success_response(payload, 'Lead locked')
    except Exception as e:
        return error_response(f"Lock Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>/lock', methods=['DELETE'])
@require_auth
def unlock_lead(lead_id):
    """حرر الـ lock بتاعك."""
    try:
        result = db.rpc('release_lead_lock', {
            'p_lead_id':     lead_id,
            'p_employee_id': request.user_id,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            return error_response(payload, 403)

        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'lead_unlocked',
        }).execute()
        return success_response(payload, 'Lead unlocked')
    except Exception as e:
        return error_response(f"Unlock Error: {str(e)}", 500)


# ==================== LEAD NOTES ====================

@app.route('/api/leads/bulk-return', methods=['POST'])
@rate_limit('lead_bulk_return', max_per_min=5)
def bulk_return_leads():
    """إرجاع مجموعة ليدز للسيستم مرة واحدة."""
    data = request.json or {}
    lead_ids = data.get('lead_ids', [])
    reason = (data.get('reason') or '').strip()
    if not lead_ids:
        return error_response('اختار ليد واحد على الأقل')
    if not reason:
        return error_response('السبب مطلوب')

    try:
        emp = db.table('employees').select('role, full_name').eq('id', request.user_id).single().execute()
        is_admin = emp.data and emp.data.get('role') in ('admin', 'manager', 'owner')
        emp_name = emp.data.get('full_name', '?') if emp.data else '?'

        returned = 0
        for lid in lead_ids:
            lead = db.table('leads').select('id, name, assigned_to, status').eq('id', lid).single().execute()
            if not lead.data:
                continue
            if lead.data.get('assigned_to') != request.user_id and not is_admin:
                continue

            db.table('leads').update({
                'assigned_to': None,
                'status': 'new',
                'updated_at': datetime.utcnow().isoformat(),
            }).eq('id', lid).execute()

            db.table('lead_notes').insert({
                'lead_id': lid,
                'employee_id': request.user_id,
                'note_text': f'\u21a9\ufe0f تم إرجاع الليد للسيستم بواسطة {emp_name}\nالسبب: {reason}',
                'is_pinned': True,
            }).execute()

            db.table('actions_log').insert({
                'employee_id': request.user_id,
                'lead_id': lid,
                'action': 'lead_returned',
                'xp_earned': 0,
                'details': {'reason': reason, 'bulk': True},
            }).execute()
            returned += 1

        return success_response({'returned_count': returned}, f'تم إرجاع {returned} ليد للسيستم')
    except Exception as e:
        return error_response(f'Bulk Return Error: {str(e)}', 500)


@app.route('/api/leads/<lead_id>/notes', methods=['GET'])
@require_auth
def list_lead_notes(lead_id):
    """كل الملاحظات المرتبطة بالليد."""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        result = db.table('lead_notes').select(
            '*, employees(full_name, avatar_url)'
        ).eq('lead_id', lead_id).order('is_pinned', desc=True).order(
            'created_at', desc=True
        ).execute()
        return success_response({'notes': result.data})
    except Exception as e:
        return error_response(f"Notes Retrieval Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>/notes', methods=['POST'])
@rate_limit('note_add', max_per_min=30)
def add_lead_note(lead_id):
    """ضيف ملاحظة على الليد (+ XP)."""
    data = request.json or {}
    note_text = (data.get('note_text') or '').strip()
    is_pinned = bool(data.get('is_pinned', False))

    if not note_text:
        return error_response('note_text is required')

    try:
        owner = db.table('leads').select('assigned_to').eq(
            'id', lead_id
        ).single().execute()
        if not owner.data:
            return error_response('Lead not found', 404)
        if owner.data['assigned_to'] != request.user_id:
            _me = db.table('employees').select('role').eq('id', request.user_id).single().execute()
            if not (_me.data and _me.data.get('role') in ('admin', 'manager', 'owner')) and not _partner_can_access_lead(lead_id, request.user_id, owner.data.get('assigned_to')):
                return error_response('Access denied', 403)

        inserted = db.table('lead_notes').insert({
            'lead_id':     lead_id,
            'employee_id': request.user_id,
            'note_text':   note_text,
            'is_pinned':   is_pinned,
        }).execute()

        # حدّث عداد الملاحظات على الليد
        lead_row = db.table('leads').select('notes_count').eq(
            'id', lead_id
        ).single().execute()
        db.table('leads').update({
            'notes_count': (lead_row.data.get('notes_count') or 0) + 1,
            'updated_at':  datetime.utcnow().isoformat(),
        }).eq('id', lead_id).execute()

        # 🎮 XP صغير (with Power Hour multiplier)
        xp_config = XP_CONFIG['note_added']
        ph_mult = get_power_hour_multiplier()
        note_xp = int(xp_config['xp'] * ph_mult)
        db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp':          note_xp,
            'p_coins':       int(xp_config['coins'] * ph_mult),
            'p_reason':      'إضافة ملاحظة على ليد',
            'p_ref_type':    'note',
        }).execute()

        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'note_added',
            'xp_earned':   note_xp,
        }).execute()

        return success_response(inserted.data[0], 'Note added')
    except Exception as e:
        return error_response(f"Add Note Error: {str(e)}", 500)


@app.route('/api/notes/<note_id>', methods=['PATCH'])
@require_auth
def update_lead_note(note_id):
    """تعديل ملاحظة (المالك فقط)."""
    data = request.json or {}
    updates = {}
    if 'note_text' in data:
        updates['note_text'] = data['note_text']
    if 'is_pinned' in data:
        updates['is_pinned'] = bool(data['is_pinned'])
    if not updates:
        return error_response('No fields to update')
    updates['updated_at'] = datetime.utcnow().isoformat()

    try:
        # الأدمن/المدير يعدّلوا أي ملاحظة؛ غيرهم بتاعهم بس
        my_role = None
        with quiet():
            _emp = db.table('employees').select('role').eq(
                'id', request.user_id
            ).single().execute()
            my_role = (_emp.data or {}).get('role')
        q = db.table('lead_notes').update(updates).eq('id', note_id)
        if my_role not in ('admin', 'manager', 'owner'):
            q = q.eq('employee_id', request.user_id)
        result = q.execute()
        if not result.data:
            return error_response('Note not found or access denied', 404)
        return success_response(result.data[0], 'Note updated')
    except Exception as e:
        return error_response(f"Update Note Error: {str(e)}", 500)


@app.route('/api/notes/<note_id>', methods=['DELETE'])
@require_auth
def delete_lead_note(note_id):
    """مسح ملاحظة (المالك فقط)."""
    try:
        _me = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        _q = db.table('lead_notes').delete().eq('id', note_id)
        if not (_me.data and _me.data.get('role') in ('admin', 'manager', 'owner')):
            _q = _q.eq('employee_id', request.user_id)
        result = _q.execute()
        if not result.data:
            return error_response('Note not found or access denied', 404)
        return success_response({'deleted': note_id}, 'Note deleted')
    except Exception as e:
        return error_response(f"Delete Note Error: {str(e)}", 500)


# ==================== LEAD HISTORY ====================

@app.route('/api/leads/<lead_id>/history', methods=['GET'])
@require_auth
def get_lead_history(lead_id):
    """
    تاريخ كامل لليد: تحويلات الحالة + آخر الأكشنز + الملاحظات.

    التعليق القديم هنا كان بيقول "بنعتمد على RLS في Supabase" —
    ده كان غلط في وضع الـdual-DB: schema_local.sql مفيهوش policies
    مفعّلة. الفحص بقى في lead_guard صراحةً.
    """
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        statuses = db.table('lead_status_history').select(
            '*, employees(full_name)'
        ).eq('lead_id', lead_id).order('changed_at', desc=True).execute()

        actions = db.table('actions_log').select(
            '*, employees(full_name)'
        ).eq('lead_id', lead_id).order('created_at', desc=True).limit(100).execute()

        return success_response({
            'status_history': statuses.data,
            'actions':        actions.data,
        })
    except Exception as e:
        return error_response(f"History Error: {str(e)}", 500)


# ==================== MEETING ACTION ====================

@app.route('/api/actions/meeting', methods=['POST'])
@require_auth
def book_meeting():
    """حجز ميتنج مع ليد (+ XP كبير)."""
    data = request.json or {}
    lead_id = data.get('lead_id')
    meeting_at = data.get('meeting_at')
    notes = data.get('notes')

    if not lead_id:
        return error_response('lead_id required')

    try:
        # حرك الحالة لـ meeting_set لو ينفع (بدون كسر الـ state machine)
        db.rpc('change_lead_status', {
            'p_lead_id':     lead_id,
            'p_employee_id': request.user_id,
            'p_new_status':  'meeting_set',
            'p_reason':      'Meeting booked',
        }).execute()

        xp_config = XP_CONFIG['meeting_booked']
        xp_result = db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp':          xp_config['xp'],
            'p_coins':       xp_config['coins'],
            'p_reason':      'حجز ميتنج',
            'p_ref_type':    'action',
        }).execute()

        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'lead_id':     lead_id,
            'action':      'meeting_booked',
            'xp_earned':   xp_config['xp'],
            'coins_earned': xp_config['coins'],
            'details': {'meeting_at': meeting_at, 'notes': notes},
        }).execute()

        return success_response({
            'xp_earned':    xp_config['xp'],
            'coins_earned': xp_config['coins'],
            'level_up':     (xp_result.data or {}).get('leveled_up', False),
        }, 'Meeting booked')
    except Exception as e:
        return error_response(f"Meeting Error: {str(e)}", 500)


# ==================== PROJECTS (CAMPAIGNS) ====================

@app.route('/api/projects', methods=['GET'])
@require_auth
def list_projects():
    """قايمة الحملات كلها."""
    try:
        search = request.args.get('search', '').strip()
        q = db.table('projects').select('*').order(
            'created_at', desc=True
        )
        if search:
            q = q.or_(or_ilike(('name', 'slug'), search))
        result = q.execute()
        return success_response({'projects': result.data})
    except Exception as e:
        return error_response(f"Projects Error: {str(e)}", 500)


@app.route('/api/projects', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('project_create', target_type='project')
def create_project():
    """إنشاء حملة جديدة (Admin)."""
    data = request.json or {}
    name = (data.get('name') or '').strip()
    slug = (data.get('slug') or '').strip().lower()

    if not name or not slug:
        return error_response('name and slug are required')
    if not re.fullmatch(r'[a-z0-9_-]{2,40}', slug):
        return error_response('Invalid slug format')

    try:
        result = db.table('projects').insert({
            'name': name,
            'slug': slug,
        }).execute()
        return success_response(result.data[0], 'Project created', 201)
    except Exception as e:
        return error_response(f"Create Project Error: {str(e)}", 500)


@app.route('/api/projects/<project_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('project_update', target_type='project')
def update_project(project_id):
    """تعديل حملة."""
    data = request.json or {}
    updates = {k: v for k, v in data.items() if k in {'name', 'slug'}}
    if not updates:
        return error_response('No fields to update')
    try:
        result = db.table('projects').update(updates).eq(
            'id', project_id
        ).execute()
        if not result.data:
            return error_response('Project not found', 404)
        return success_response(result.data[0], 'Project updated')
    except Exception as e:
        return error_response(f"Update Project Error: {str(e)}", 500)


@app.route('/api/projects/<project_id>', methods=['DELETE'])
@check_role(['admin'])
@audit_log('project_delete', target_type='project')
def admin_delete_project(project_id):
    """حذف حملة فردية."""
    try:
        # Nullify project_id in related leads and ad_campaigns
        with quiet():
            db.table('leads').update({'project_id': None}).eq('project_id', project_id).execute()
        with quiet():
            db.table('ad_campaigns').update({'project_id': None}).eq('project_id', project_id).execute()

        db.table('projects').delete().eq('id', project_id).execute()
        return success_response(None, 'تم حذف الحملة بنجاح')
    except Exception as e:
        return error_response(f"Delete Project Error: {str(e)}", 500)


@app.route('/api/projects/delete-multiple', methods=['POST'])
@check_role(['admin'])
@audit_log('projects_bulk_delete', target_type='project')
def admin_delete_multiple_projects():
    """حذف جماعي للحملات."""
    try:
        body = request.get_json() or {}
        project_ids = body.get('ids', [])
        if not project_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # Nullify project_id in related leads and ad_campaigns
        with quiet():
            db.table('leads').update({'project_id': None}).in_('project_id', project_ids).execute()
        with quiet():
            db.table('ad_campaigns').update({'project_id': None}).in_('project_id', project_ids).execute()

        db.table('projects').delete().in_('id', project_ids).execute()
        return success_response(None, f'تم حذف {len(project_ids)} من الحملات بنجاح')
    except Exception as e:
        return error_response(f"Projects Bulk Delete Error: {str(e)}", 500)


@app.route('/api/projects/<project_id>/stats', methods=['GET'])
@require_auth
def project_stats(project_id):
    """إحصائيات حملة واحدة."""
    try:
        all_leads = db.table('leads').select(
            'status', count='exact'
        ).eq('project_id', project_id).execute()

        buckets = {}
        for row in (all_leads.data or []):
            buckets[row['status']] = buckets.get(row['status'], 0) + 1

        return success_response({
            'project_id':  project_id,
            'total_leads': all_leads.count,
            'by_status':   buckets,
        })
    except Exception as e:
        return error_response(f"Project Stats Error: {str(e)}", 500)


# ==================== TEAMS ====================

@app.route('/api/teams', methods=['GET'])
@require_auth
def list_teams():
    """قايمة الفرق."""
    try:
        result = db.table('teams').select(
            '*, manager:employees!teams_manager_id_fkey(full_name, avatar_url)'
        ).eq('is_active', True).order('total_xp', desc=True).execute()
        return success_response({'teams': result.data})
    except Exception as e:
        return error_response(f"Teams Error: {str(e)}", 500)


@app.route('/api/teams', methods=['POST'])
@check_role(['admin'])
@audit_log('team_create', target_type='team')
def create_team():
    """إنشاء فريق جديد."""
    data = request.json or {}
    name = (data.get('name') or '').strip()
    slug = (data.get('slug') or '').strip().lower()
    manager_id = data.get('manager_id')
    color = data.get('color', '#6366F1')

    if not name or not slug:
        return error_response('name and slug are required')

    try:
        result = db.table('teams').insert({
            'name':       name,
            'slug':       slug,
            'manager_id': manager_id,
            'color':      color,
        }).execute()
        return success_response(result.data[0], 'Team created', 201)
    except Exception as e:
        return error_response(f"Create Team Error: {str(e)}", 500)


@app.route('/api/teams/<team_id>/members', methods=['POST'])
@check_role(['admin', 'manager'])
def add_team_member(team_id):
    """ضيف موظف لفريق."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    if not employee_id:
        return error_response('employee_id required')

    try:
        result = db.table('employees').update({
            'team_id': team_id,
        }).eq('id', employee_id).execute()
        if not result.data:
            return error_response('Employee not found', 404)
        return success_response(result.data[0], 'Member added')
    except Exception as e:
        return error_response(f"Add Member Error: {str(e)}", 500)


# ==================== MANAGER DASHBOARD ====================

@app.route('/api/manager/dashboard', methods=['GET'])
@check_role(['admin', 'manager'])
def manager_dashboard():
    """
    لوحة تحكم المدير: أداء الفريق التفصيلي.
    - المدير بيشوف فريقه فقط
    - الأدمن بيشوف الكل
    """
    try:
        # هات team بتاع المدير الحالي
        me = db.table('employees').select('role, team').eq(
            'id', request.user_id
        ).single().execute()

        emp_query = db.table('employees').select(
            'id, full_name, avatar_url, level, title, total_xp, current_xp,'
            ' syb_coins, total_deals, total_messages, total_calls,'
            ' daily_streak, last_action_at, team'
        ).eq('is_active', True)

        if me.data.get('role') == 'manager' and me.data.get('team'):
            emp_query = emp_query.eq('team', me.data['team'])

        members = emp_query.order('total_xp', desc=True).execute()

        today = datetime.utcnow().date()
        week_ago = (today - timedelta(days=7)).isoformat()
        member_ids = [m['id'] for m in (members.data or [])]

        # أكشنز آخر 7 أيام
        actions = []
        if member_ids:
            actions_res = db.table('actions_log').select(
                'employee_id, action, xp_earned, created_at'
            ).gte('created_at', week_ago).in_(
                'employee_id', member_ids
            ).execute()
            actions = actions_res.data or []

        # لخّص الأكشنز لكل موظف
        per_emp = {}
        for a in actions:
            bucket = per_emp.setdefault(a['employee_id'], {
                'messages': 0, 'calls': 0, 'deals': 0,
                'meetings': 0, 'xp_7d': 0,
            })
            bucket['xp_7d'] += a['xp_earned'] or 0
            if a['action'] == 'whatsapp_sent':
                bucket['messages'] += 1
            elif a['action'] == 'call_made':
                bucket['calls'] += 1
            elif a['action'] == 'deal_closed':
                bucket['deals'] += 1
            elif a['action'] == 'meeting_booked':
                bucket['meetings'] += 1

        enriched = []
        for m in (members.data or []):
            stats = per_emp.get(m['id'], {
                'messages': 0, 'calls': 0, 'deals': 0, 'meetings': 0, 'xp_7d': 0,
            })
            m['week_stats'] = stats
            enriched.append(m)

        return success_response({
            'members':   enriched,
            'summary': {
                'team_size':   len(enriched),
                'total_xp':    sum(m['total_xp'] for m in enriched),
                'total_deals': sum(m['total_deals'] for m in enriched),
                'xp_7d':       sum(m['week_stats']['xp_7d'] for m in enriched),
            },
        })
    except Exception as e:
        return error_response(f"Manager Dashboard Error: {str(e)}", 500)


# ==================== ACTIVITY FEED (Real-time via polling) ====================

@app.route('/api/feed', methods=['GET'])
@require_auth
def get_activity_feed():
    """
    آخر الأحداث في الشركة (closed deals, level ups, purchases...).
    يدعم pagination عن طريق `since` timestamp عشان polling خفيف.
    """
    try:
        since = request.args.get('since')
        limit = min(int(request.args.get('limit', 50)), 200)

        query = db.table('activity_feed').select(
            '*, employees(full_name, avatar_url, level, title)'
        ).eq('is_public', True).order('created_at', desc=True).limit(limit)

        if since:
            query = query.gt('created_at', since)

        result = query.execute()
        return success_response({
            'events': result.data,
            'count':  len(result.data or []),
        })
    except Exception as e:
        return error_response(f"Feed Error: {str(e)}", 500)


@app.route('/api/my/notifications', methods=['GET'])
@require_auth
def my_notifications():
    """إشعارات الموظف الشخصية (polling) — تشتغل مع الداتابيز المحلي."""
    try:
        since = request.args.get('since')
        limit = min(int(request.args.get('limit', 30)), 100)
        query = db.table('activity_feed').select(
            'id, event_type, title, message, icon, created_at, metadata'
        ).eq('employee_id', request.user_id).order('created_at', desc=True).limit(limit)
        if since:
            query = query.gt('created_at', since)
        result = query.execute()
        return success_response({
            'events': result.data or [],
            'count':  len(result.data or []),
            'server_time': datetime.utcnow().isoformat(),
        })
    except Exception as e:
        return error_response(f"Notifications Error: {str(e)}", 500)


# =====================================================================
# PHASE 9 — BUSINESS FEATURES
#   * Password reset + 2FA
#   * Granular permissions
#   * Data retention (archive + GDPR delete)
#   * Stripe billing webhook (scaffold)
# =====================================================================

# ---------- 9.0  permission helpers ----------------------------------

# has_permission / require_permission / _my_role اتنقلوا لـcore.py
# عشان الموديولات تستخدمهم من غير دورة استيراد. متعرّفين هنا
# بالاستيراد فوق — الاستعمال في app.py زي ما هو.


@app.route('/api/me/permissions', methods=['GET'])
@require_auth
def my_permissions():
    try:
        emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        # الافتراضي كان 'agent' — قيمة مش موجودة في user_role، فكان
        # بيرجّع صلاحيات فاضية بدل صلاحيات المندوب.
        role = (emp.data or {}).get('role') or 'sales_agent'
        perms = db.table('role_permissions').select('permission').eq('role', role).execute()
        return success_response({
            'role': role,
            'permissions': [p['permission'] for p in (perms.data or [])],
        })
    except Exception as e:
        return error_response(str(e), 500)


# ---------- 9.1  password reset -------------------------------------

@app.route('/api/auth/password/reset-request', methods=['POST'])
def password_reset_request():
    """Kicks off Supabase's email-reset flow. Always returns success to avoid email enumeration."""
    # بالـIP مش بالمستخدم — المسار ده مفتوح عن قصد، ومن غير حد
    # أقصى أي حد يقدر يقصف موظف بإيميلات إعادة تعيين
    if not _ip_rate_ok('pwreset', max_per_min=5):
        return error_response('Too many requests', 429)

    data = request.json or {}
    email = (data.get('email') or '').strip().lower()
    if not email:
        return error_response('email required', 400)
    try:
        redirect_to = os.getenv('PASSWORD_RESET_REDIRECT', '')
        supabase.auth.reset_password_for_email(
            email,
            {'redirect_to': redirect_to} if redirect_to else None,
        )
    except Exception:
        logger.debug('عطل مكتوم في app.py:4837', exc_info=True)
    return success_response({'sent': True}, 'If that email exists, a reset link was sent')


@app.route('/api/auth/password/update', methods=['POST'])
@require_auth
@rate_limit('pw_update', max_per_min=5)
def password_update():
    data = request.json or {}
    new_password = data.get('new_password') or ''
    if len(new_password) < 8:
        return error_response('password must be at least 8 characters', 400)
    try:
        # ⚠️ كان `supabase.auth.update_user({...})` — وده **مكانش
        # بيشتغل خالص**.
        #
        # `supabase` هنا هو الكلاينت العام بمفتاح الخدمة، المتعمّل
        # مرة واحدة وقت الإقلاع (db_client.init_clients). و
        # `auth.update_user` بتشتغل على **جلسة الكلاينت** — والكلاينت
        # ده مفيهوش جلسة أصلاً، محدش عمل عليه sign_in. النتيجة
        # `AuthSessionMissingError` بترجع للمستخدم كـ400 غامضة.
        #
        # يعني «تغيير كلمة السر» في الواجهة (admin.html) وفي تطبيق
        # الموبايل (apps/mobile/lib/api.js) كان بيفشل **دايماً**.
        #
        # `admin.update_user_by_id` هي الصح مع مفتاح الخدمة: بتاخد
        # الهوية صراحةً بدل ما تعتمد على جلسة مش موجودة. ودي نفس
        # الدالة المستخدمة في ٥ مواضع تانية في الملف ده (٣٧٨٥،
        # ٣٨٢٧، ٣٨٣٣ …) وشغالة هناك.
        #
        # الهوية جاية من `request.user_id` — يعني من التوكن المتحقق
        # منه، مش من البودي. المستخدم مايقدرش يغيّر باسورد حد تاني.
        supabase.auth.admin.update_user_by_id(
            request.user_id, {'password': new_password})
        return success_response({'updated': True})
    except Exception as e:
        logger.warning('فشل تغيير كلمة السر للمستخدم %s: %s',
                       request.user_id, e)
        return error_response(str(e), 400)


# ---------- 9.2  MFA / 2FA ------------------------------------------
#
# ⚠️ **المسارات الخمسة تحت مش شغالة، ومحدش بينده عليها.**
#
# نفس سبب عطل تغيير كلمة السر فوق: `supabase.auth.mfa.*` بتشتغل على
# **جلسة الكلاينت**، و`supabase` هنا كلاينت عام بمفتاح خدمة من غير
# أي جلسة. كل نداء بيرجّع خطأ جلسة مفقودة كـ400.
#
# والفرق عن تغيير كلمة السر إن مفيش `admin.*` مقابلة: واجهة الأدمن
# في Supabase مابتدعمش تسجيل عامل MFA لمستخدم. التسجيل **لازم**
# يتم بجلسة المستخدم نفسه.
#
# يعني الإصلاح مش تصحيح سطر — ده تغيير معماري: إما
#   ١. الواجهة تنده Supabase JS مباشرةً (عندها الجلسة فعلاً) — وده
#      المعمار المتعارف عليه للـMFA، أو
#   ٢. الباك إند يعمل كلاينت لكل طلب بجلسة المستخدم، وده محتاج
#      الـrefresh token مش الـaccess token اللي إحنا شايفينه.
#
# سايبينها زي ما هي عن قصد **مش** مصلّحينها بالتخمين: مفيش أي كود
# في الواجهة ولا في تطبيق الموبايل بينده المسارات دي (اتأكدنا)،
# فمفيش مستخدم متأثر، وإعادة كتابتها من غير ما نقدر نجرّبها ضد
# Supabase حقيقي هتبقى تخمين مش إصلاح.
#
# التعليق ده موجود عشان اللي يقرا الكود بعد كده مايفترضش إنها شغالة.

def _log_mfa(event, factor_type=None):
    with quiet():
        db.table('mfa_audit').insert({
            'user_id': request.user_id,
            'event': event,
            'factor_type': factor_type,
            'ip': request.remote_addr,
            'user_agent': request.headers.get('User-Agent', '')[:255],
        }).execute()


# ⚠️ **مسارات الـMFA دي مابتشتغلش من السيرفر — ومستحيل تشتغل.**
#
# `supabase.auth.mfa.*` بتشتغل على **جلسة الكلاينت**، والكلاينت هنا
# متعمّل بمفتاح الخدمة وقت الإقلاع ومحدش عمل عليه sign_in. النتيجة
# «Auth session missing!» على طول — اتقاس على الإنتاج ٨ سبتمبر ٢٠٢٦
# وده سبب إن صفر حساب كان مفعّل عليه 2FA.
#
# (نفس الغلط بالظبط كان في تغيير كلمة السر — شوف التعليق الطويل في
# `change_password` تحت.)
#
# التسجيل الحقيقي بيتم في المتصفح بجلسة المستخدم نفسه:
# `static/js/mfa.js` في صفحة «حسابي». المسارات سايبة بترد رسالة
# واضحة بدل ما تفضل ترمي خطأ غامض للي يجرّبها.
_MFA_SERVER_SIDE_NOTE = ('التحقق بخطوتين بيتفعّل من صفحة «حسابي» في المتصفح — '
                         'التسجيل محتاج جلسة المستخدم نفسه')


@app.route('/api/auth/mfa/enroll', methods=['POST'])
@require_auth
@rate_limit('mfa_enroll', max_per_min=5)
def mfa_enroll():
    """يبدأ تسجيل عامل TOTP.

    مابيشتغلش من السيرفر — شوف الشرح فوق. التسجيل في المتصفح.
    """
    return error_response(_MFA_SERVER_SIDE_NOTE, 400)


@app.route('/api/auth/mfa/challenge', methods=['POST'])
@require_auth
@rate_limit('mfa_challenge', max_per_min=10)
def mfa_challenge():
    """يفتح محاولة تحقق لعامل مسجّل.

    مابيشتغلش من السيرفر — شوف الشرح فوق. التسجيل في المتصفح.
    """
    return error_response(_MFA_SERVER_SIDE_NOTE, 400)


@app.route('/api/auth/mfa/verify', methods=['POST'])
@require_auth
@rate_limit('mfa_verify', max_per_min=6)
def mfa_verify():
    """يتحقق من الكود ويثبّت العامل.

    مابيشتغلش من السيرفر — شوف الشرح فوق. التسجيل في المتصفح.
    """
    return error_response(_MFA_SERVER_SIDE_NOTE, 400)


@app.route('/api/auth/mfa/unenroll', methods=['POST'])
@require_auth
@rate_limit('mfa_unenroll', max_per_min=5)
def mfa_unenroll():
    """يشيل عامل مسجّل.

    مابيشتغلش من السيرفر — شوف الشرح فوق. التسجيل في المتصفح.
    """
    return error_response(_MFA_SERVER_SIDE_NOTE, 400)


# ---------- 9.3  data retention: archive + GDPR ---------------------

@app.route('/api/admin/leads/<lead_id>/archive', methods=['POST'])
@require_permission('leads.archive')
@audit_log('lead_archive', 'lead')
def archive_lead(lead_id):
    try:
        db.table('leads').update({
            'archived_at': datetime.utcnow().isoformat(),
            'is_active': False,
        }).eq('id', lead_id).execute()
        return success_response({'archived': True, 'lead_id': lead_id})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/retention/run', methods=['POST'])
@require_permission('leads.archive')
@audit_log('retention_run')
def run_retention():
    """Auto-archive closed_won/lost leads older than N days."""
    days = int((request.json or {}).get('days', 365))
    try:
        resp = db.rpc('auto_archive_stale_leads', {'p_days': days}).execute()
        return success_response({'archived_count': resp.data, 'days': days})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/admin/users/<user_id>/gdpr-delete', methods=['POST'])
@require_accounts_owner
@audit_log('gdpr_delete', 'user')
def gdpr_delete_user(user_id):
    """Right-to-delete: anonymise + revoke. Cannot be undone."""
    confirm = (request.json or {}).get('confirm')
    if confirm != 'DELETE':
        return error_response('confirm field must equal "DELETE"', 400)
    try:
        resp = db.rpc('gdpr_delete_employee', {'p_user_id': user_id}).execute()
        payload = resp.data or {}
        if not payload.get('success'):
            return error_response(payload.get('error', 'gdpr_failed'), 400)
        return success_response(payload)
    except Exception as e:
        return error_response(str(e), 500)


# ---------- 9.4  billing — Stripe webhook scaffold ------------------

def _verify_stripe_signature(raw_body: bytes, sig_header: str) -> bool:
    """Stripe's t=...,v1=... HMAC-SHA256 scheme. Fails closed if unconfigured."""
    secret = os.getenv('STRIPE_WEBHOOK_SECRET', '')
    if not secret:
        # ⚠️ كان `return True  # dev mode: accept unsigned`.
        #
        # ده أخطر من نسختين ميتا: الويبهوك ده بيكتب في جدول
        # `subscriptions`. طلب غير موقّع بـ
        #     {"id":"x","type":"customer.subscription.created",
        #      "data":{"object":{"metadata":{"organization_id":"…"},
        #                        "status":"active"}}}
        # كان بيدّي أي شركة خطة مدفوعة ومفعّلة — ببلاش، من غير
        # أي تعامل مع سترايب أصلاً.
        #
        # «وضع التطوير» مش عذر: نفس الكود بيتنشر على السيرفر، والفرق
        # الوحيد متغيّر بيئة ممكن يُنسى — وده بالظبط سيناريو الفشل.
        logger.error('سترايب: STRIPE_WEBHOOK_SECRET مش متظبط — كل '
                     'طلبات الويبهوك مرفوضة. هاته من لوحة سترايب '
                     '(Developers → Webhooks → Signing secret).')
        return False
    if not sig_header:
        return False
    try:
        parts = dict(p.split('=', 1) for p in sig_header.split(','))
        timestamp, v1 = parts.get('t'), parts.get('v1')
        if not timestamp or not v1:
            return False
        signed = f'{timestamp}.{raw_body.decode("utf-8", "ignore")}'.encode()
        expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, v1)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:5003)', exc_info=True)
        return False


@app.route('/api/billing/webhooks/stripe', methods=['POST'])
def stripe_webhook():
    raw = request.get_data()
    sig = request.headers.get('Stripe-Signature', '')
    if not _verify_stripe_signature(raw, sig):
        return error_response('bad signature', 400)
    try:
        event = request.json or {}
        event_id = event.get('id')
        etype    = event.get('type', '')
        if not event_id:
            return error_response('missing event id', 400)

        # idempotency: skip if we've already processed this event
        existing = db.table('stripe_events').select('id').eq('id', event_id).execute()
        if existing.data:
            return success_response({'status': 'duplicate', 'id': event_id})

        db.table('stripe_events').insert({
            'id': event_id, 'type': etype, 'payload': event,
        }).execute()

        obj = (event.get('data') or {}).get('object', {}) or {}

        # minimal event handlers — expand as billing needs grow
        if etype in ('customer.subscription.created', 'customer.subscription.updated'):
            org_id = (obj.get('metadata') or {}).get('organization_id')
            if org_id:
                db.table('subscriptions').upsert({
                    'organization_id':        org_id,
                    'stripe_customer_id':     obj.get('customer'),
                    'stripe_subscription_id': obj.get('id'),
                    'plan':   ((obj.get('items', {}).get('data') or [{}])[0]
                               .get('price', {}).get('lookup_key') or 'free'),
                    'status': obj.get('status', 'active'),
                    'cancel_at_period_end': obj.get('cancel_at_period_end', False),
                    'current_period_end':   (
                        datetime.utcfromtimestamp(obj['current_period_end']).isoformat()
                        if obj.get('current_period_end') else None
                    ),
                }, on_conflict='stripe_subscription_id').execute()

        elif etype == 'customer.subscription.deleted':
            sub_id = obj.get('id')
            if sub_id:
                db.table('subscriptions').update({
                    'status': 'canceled',
                }).eq('stripe_subscription_id', sub_id).execute()

        db.table('stripe_events').update({
            'processed_at': datetime.utcnow().isoformat(),
        }).eq('id', event_id).execute()

        return success_response({'received': True, 'type': etype})
    except Exception as e:
        return error_response(f'stripe webhook error: {e}', 500)


@app.route('/api/billing/subscription', methods=['GET'])
@require_permission('billing.view')
def get_subscription():
    try:
        emp = db.table('employees').select('organization_id').eq(
            'id', request.user_id).single().execute()
        org_id = (emp.data or {}).get('organization_id')
        if not org_id:
            return success_response({'subscription': None})
        sub = db.table('subscriptions').select('*').eq(
            'organization_id', org_id).order('created_at', desc=True).limit(1).execute()
        return success_response({'subscription': (sub.data or [None])[0]})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/billing/checkout', methods=['POST'])
@check_role(['admin'])
def billing_checkout():
    """Create Stripe Checkout session for plan upgrade."""
    stripe_key = os.getenv('STRIPE_SECRET_KEY')
    if not stripe_key:
        return success_response({'url': None, 'message': 'Stripe not configured'})
    try:
        import stripe
        stripe.api_key = stripe_key
        data = request.json or {}
        plan = data.get('plan', 'pro')
        price_lookup = {'pro': os.getenv('STRIPE_PRICE_PRO', 'price_pro'),
                        'enterprise': os.getenv('STRIPE_PRICE_ENTERPRISE', 'price_enterprise')}
        emp = db.table('employees').select('organization_id, email').eq(
            'id', request.user_id).single().execute()
        org_id = (emp.data or {}).get('organization_id', request.user_id)
        session = stripe.checkout.Session.create(
            mode='subscription',
            line_items=[{'price': price_lookup.get(plan, plan), 'quantity': 1}],
            success_url=request.host_url + 'admin?billing=success',
            cancel_url=request.host_url + 'admin?billing=cancel',
            metadata={'organization_id': org_id},
            customer_email=(emp.data or {}).get('email'),
        )
        return success_response({'url': session.url})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/billing/portal', methods=['POST'])
@check_role(['admin'])
def billing_portal():
    """Create Stripe Customer Portal session for self-serve management."""
    stripe_key = os.getenv('STRIPE_SECRET_KEY')
    if not stripe_key:
        return success_response({'url': None, 'message': 'Stripe not configured'})
    try:
        import stripe
        stripe.api_key = stripe_key
        emp = db.table('employees').select('organization_id').eq(
            'id', request.user_id).single().execute()
        org_id = (emp.data or {}).get('organization_id')
        if not org_id:
            return error_response('No organization found', 400)
        sub = db.table('subscriptions').select('stripe_customer_id').eq(
            'organization_id', org_id).order('created_at', desc=True).limit(1).execute()
        cust_id = (sub.data[0] if sub.data else {}).get('stripe_customer_id')
        if not cust_id:
            return error_response('No Stripe customer found', 400)
        session = stripe.billing_portal.Session.create(
            customer=cust_id,
            return_url=request.host_url + 'admin?view=billing',
        )
        return success_response({'url': session.url})
    except Exception as e:
        return error_response(str(e), 500)


# ==================== LISTINGS ====================

@app.route('/api/listings', methods=['GET'])
@require_auth
def get_listings():
    try:
        per_page = min(int(request.args.get('per_page', 50)), 200)
        listing_type = request.args.get('listing_type')
        status = request.args.get('status')
        search = request.args.get('search', '').strip()

        q = db.table('listings').select('*, owners(name, phone), agents:employees!listings_agent_id_fkey(full_name)').order('created_at', desc=True).limit(per_page)
        if listing_type:
            q = q.eq('listing_type', listing_type)
        if status:
            q = q.eq('status', status)
        if search:
            q = q.or_(or_ilike(
                ('title', 'location', 'building_name', 'reference_number'),
                search))
        data = q.execute()
        return success_response({'listings': data.data})
    except Exception:
        return success_response({'listings': []})


@app.route('/api/listings', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_listing():
    try:
        body = request.get_json()
        if not body or not body.get('title'):
            return error_response('Title is required')
        # Auto-geocode
        _loc = body.get('location') or body.get('district') or ''
        _lat = body.get('lat'); _lng = body.get('lng')
        if _loc and not _lat:
            _lat, _lng = geocode_location(_loc, body.get('city', 'Dubai'))

        row = {
            'title':         body['title'],
            'description':   body.get('description'),
            'property_type': body.get('property_type', 'apartment'),
            'listing_type':  body.get('listing_type', 'sale'),
            'price':         body.get('price'),
            'area_sqft':     body.get('area_sqft'),
            'bedrooms':      body.get('bedrooms'),
            'bathrooms':     body.get('bathrooms'),
            'location':      body.get('location'),
            'lat':           _lat,
            'lng':           _lng,
            'building_name': body.get('building_name'),
            'owner_id':      body.get('owner_id'),
            'agent_id':      request.user_id,
            'permit_number': body.get('permit_number'),
            'images':        body.get('images'),
            'city':          body.get('city'),
            'status':        body.get('status', 'available'),
            'features':      body.get('features') or [],
            'reference_number': body.get('reference_number'),
            'floor_number':  body.get('floor_number'),
            'parking_spots': body.get('parking_spots'),
            'video_url':     body.get('video_url'),
        }
        data = db.table('listings').insert(row).execute()
        return success_response({'listing': data.data[0] if data.data else {}}, 'Listing created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/listings/<listing_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_listing(listing_id):
    try:
        body = request.get_json()
        allowed = ['title', 'description', 'property_type', 'listing_type', 'price',
                   'area_sqft', 'bedrooms', 'bathrooms', 'location', 'building_name', 'city',
                   'owner_id', 'status', 'permit_number', 'lat', 'lng', 'features', 'images', 'video_url',
                   'reference_number', 'floor_number', 'parking_spots']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('listings').update(updates).eq('id', listing_id).execute()
        return success_response({'listing': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/listings/<listing_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('listing_delete', target_type='listing')
def delete_listing(listing_id):
    """
    حذف عقار.

    ⚠️ المسار ده **مكانش موجود خالص**. `/api/listings` كان فيه
    GET وPOST وPATCH وبس — يعني عقار اتضاف بالغلط مفيش طريقة
    تشيله من الواجهة. الليدز عندها حذف والمشاريع عندها حذف،
    العقارات لأ. (اكتشفناها لما احتجنا نمسح عقار اختبار
    واضطرينا ننزل على قاعدة البيانات مباشرةً.)

    ⚠️ **مش حذف أعمى.** جدولين بيشاوروا على العقار:
        transactions.listing_id   — معاملة مالية
        offer_items.listing_id    — بند في عرض مبعوت للعميل

    حذف عقار وراه معاملة معناه سجل مالي بيشاور على حاجة مش
    موجودة — وده أسوأ من إن العقار يفضل. فبنرفض ونقول السبب،
    والمستخدم يقرر: يمسح المعاملة الأول، أو يغيّر حالة العقار
    لـ`sold`/`archived` بدل الحذف.
    """
    try:
        cur = db.table('listings').select('id, title').eq(
            'id', listing_id).limit(1).execute()
        if not cur.data:
            return error_response('العقار غير موجود', 404)

        blockers = []
        with quiet('فحص ارتباطات العقار'):
            t = db.table('transactions').select('id', count='exact').eq(
                'listing_id', listing_id).limit(0).execute()
            n = getattr(t, 'count', 0) or 0
            if n:
                blockers.append(f'{n} معاملة')
        with quiet('فحص بنود العروض'):
            o = db.table('offer_items').select('id', count='exact').eq(
                'listing_id', listing_id).limit(0).execute()
            n = getattr(o, 'count', 0) or 0
            if n:
                blockers.append(f'{n} بند في عروض')

        if blockers:
            return error_response(
                'مينفعش تمسح العقار ده — مرتبط بـ' + ' و'.join(blockers) +
                '. امسحهم الأول، أو غيّر حالة العقار بدل ما تمسحه.', 409)

        db.table('listings').delete().eq('id', listing_id).execute()
        return success_response(
            {'deleted': listing_id}, 'تم حذف العقار ✅')
    except Exception as e:
        logger.exception('حذف العقار %s فشل', listing_id)
        return error_response(f'خطأ في الحذف: {e}', 500)


def scrape_listing_from_url(url):
    """
    Scrapes listing data from a public URL (Property Finder, Bayut, etc.).
    Extracts structured schema data or falls back to OG tags and regex.
    """
    import json
    import re

    import requests

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Referer': 'https://www.google.com/'
    }

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code != 200:
            raise Exception(f"خطأ في الاتصال بالرابط: كود {resp.status_code}")
        html = resp.text
    except Exception as e:
        raise Exception(f"لم نتمكن من جلب صفحة العقار: {str(e)}") from e

    scraped = {
        'title': '',
        'description': '',
        'property_type': 'apartment',
        'listing_type': 'sale',
        'price': None,
        'currency': 'AED',
        'area_sqft': None,
        'bedrooms': None,
        'bathrooms': None,
        'location': '',
        'building_name': '',
        'lat': None,
        'lng': None,
        'images': [],
        'permit_number': '',
        'reference_number': ''
    }

    # Detect listing type from URL or content
    url_lower = url.lower()
    if 'rent' in url_lower or 'lease' in url_lower:
        scraped['listing_type'] = 'rent'
    elif 'buy' in url_lower or 'sale' in url_lower:
        scraped['listing_type'] = 'sale'

    # Detect property type from URL
    for pt in ['apartment', 'villa', 'townhouse', 'penthouse', 'duplex', 'loft', 'land', 'office', 'retail']:
        if pt in url_lower:
            scraped['property_type'] = pt
            break

    # Parse application/ld+json script tags
    ld_jsons = re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.DOTALL)
    for ld_text in ld_jsons:
        try:
            data = json.loads(ld_text.strip())
            items = []
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get('@graph', [data])

            for item in items:
                if not isinstance(item, dict):
                    continue
                itype = item.get('@type', '')
                if isinstance(itype, list):
                    itype = itype[0] if itype else ''

                is_listing = any(t in str(itype).lower() for t in ['residence', 'apartment', 'house', 'accommodation', 'product', 'place', 'listing'])
                if is_listing or not scraped['title']:
                    if item.get('name') and not scraped['title']:
                        scraped['title'] = item.get('name')
                    if item.get('description') and not scraped['description']:
                        scraped['description'] = item.get('description')

                    offers = item.get('offers')
                    if offers:
                        if isinstance(offers, list):
                            offers = offers[0]
                        if isinstance(offers, dict):
                            price = offers.get('price')
                            if price:
                                with contextlib.suppress(ValueError):
                                    scraped['price'] = float(re.sub(r'[^\d.]', '', str(price)))
                            if offers.get('priceCurrency'):
                                scraped['currency'] = offers.get('priceCurrency')

                    floor_size = item.get('floorSize')
                    if floor_size:
                        if isinstance(floor_size, dict):
                            val = floor_size.get('value')
                            if val:
                                with contextlib.suppress(ValueError):
                                    scraped['area_sqft'] = float(re.sub(r'[^\d.]', '', str(val)))
                        else:
                            with contextlib.suppress(ValueError):
                                scraped['area_sqft'] = float(re.sub(r'[^\d.]', '', str(floor_size)))

                    for bed_key in ['numberOfRooms', 'bedrooms', 'numBedrooms']:
                        if item.get(bed_key):
                            with contextlib.suppress(ValueError):
                                scraped['bedrooms'] = int(item.get(bed_key))
                    for bath_key in ['numberOfBathroomsTotal', 'bathrooms', 'numBathrooms']:
                        if item.get(bath_key):
                            with contextlib.suppress(ValueError):
                                scraped['bathrooms'] = int(item.get(bath_key))

                    address = item.get('address')
                    if address:
                        if isinstance(address, dict):
                            parts = []
                            for k in ['streetAddress', 'addressLocality', 'addressRegion', 'addressCountry']:
                                if address.get(k):
                                    parts.append(address.get(k))
                            if parts:
                                scraped['location'] = ', '.join(parts)
                        elif isinstance(address, str):
                            scraped['location'] = address

                    geo = item.get('geo')
                    if geo and isinstance(geo, dict):
                        lat = geo.get('latitude') or geo.get('lat')
                        lng = geo.get('longitude') or geo.get('lng')
                        if lat and lng:
                            try:
                                scraped['lat'] = float(lat)
                                scraped['lng'] = float(lng)
                            except ValueError:
                                logger.debug('عطل مكتوم في app.py:5358', exc_info=True)

                    images = item.get('image')
                    if images:
                        if isinstance(images, list):
                            scraped['images'] = [img.get('contentUrl') if isinstance(img, dict) else img for img in images if img]
                        elif isinstance(images, dict):
                            scraped['images'] = [images.get('contentUrl') or images.get('url')]
                        elif isinstance(images, str):
                            scraped['images'] = [images]
        except Exception:
            logger.debug('عطل مكتوم في app.py:5369', exc_info=True)

    if scraped['description']:
        scraped['description'] = re.sub(r'<[^>]*>', '', scraped['description']).strip()

    # Fallbacks
    if not scraped['title']:
        title_m = re.search(r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if title_m:
            scraped['title'] = title_m.group(1).strip()
        else:
            title_m = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE)
            if title_m:
                scraped['title'] = title_m.group(1).strip()

    if not scraped['description']:
        desc_m = re.search(r'<meta[^>]*property=["\']og:description["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if desc_m:
            scraped['description'] = desc_m.group(1).strip()

    if not scraped['images']:
        img_m = re.findall(r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\'](.*?)["\']', html, re.IGNORECASE)
        if img_m:
            scraped['images'] = [img.strip() for img in img_m if img]

    if not scraped['price']:
        price_m = re.search(r'(?:AED|USD|EGP|Price)\s*[:]?\s*([\d,]+)', html, re.IGNORECASE)
        if price_m:
            with contextlib.suppress(ValueError):
                scraped['price'] = float(price_m.group(1).replace(',', ''))

    if not scraped['bedrooms']:
        bed_m = re.search(r'(\d+)\s*(?:bed|bedroom|bd|غرفة|غرف)', html, re.IGNORECASE)
        if bed_m:
            with contextlib.suppress(ValueError):
                scraped['bedrooms'] = int(bed_m.group(1))

    if not scraped['bathrooms']:
        bath_m = re.search(r'(\d+)\s*(?:bath|bathroom|ba|حمام|حمامات)', html, re.IGNORECASE)
        if bath_m:
            with contextlib.suppress(ValueError):
                scraped['bathrooms'] = int(bath_m.group(1))

    if not scraped['area_sqft']:
        area_m = re.search(r'(\d+[\d,]*)\s*(?:sqft|sq\.?\s*ft\.?|متر|م٢|متر مربع)', html, re.IGNORECASE)
        if area_m:
            with contextlib.suppress(ValueError):
                scraped['area_sqft'] = float(area_m.group(1).replace(',', ''))

    permit_m = re.search(r'(?:permit number|permit|رقم التصريح|license)\s*(?::|is)?\s*([a-zA-Z0-9-]+)', html, re.IGNORECASE)
    if permit_m:
        scraped['permit_number'] = permit_m.group(1).strip()

    ref_m = re.search(r'(?:reference number|reference|ref|المرجع|مرجع)\s*(?::|is)?\s*([a-zA-Z0-9-]+)', html, re.IGNORECASE)
    if ref_m:
        scraped['reference_number'] = ref_m.group(1).strip()

    if not scraped['title']:
        scraped['title'] = "Imported Listing"

    # Clean up duplicate/empty images
    if scraped['images']:
        seen = set()
        clean_imgs = []
        for img in scraped['images']:
            if img and img.startswith('http') and img not in seen:
                seen.add(img)
                clean_imgs.append(img)
        scraped['images'] = clean_imgs
    else:
        scraped['images'] = []

    return scraped


@app.route('/api/listings/import-url', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@rate_limit('listing_import_url', max_per_min=10)
def import_listing_from_url():
    """Import property listing from a public URL."""
    try:
        body = request.get_json()
        if not body or not body.get('url'):
            return error_response('الرابط مطلوب للبدء بالاستيراد')

        url = body['url'].strip()
        # ⚠️ إعلان Property Finder متزامن عندنا أصلاً؟ رجّعه بدل ما نكرّره.
        # ولو مش موجود، Property Finder بيرد 403 على عناوين الداتا سنتر
        # (شوف pf_link.py) — فالرسالة لازم تقول كده بدل «كود 403» الخام.
        import pf_link
        _pf = pf_link.find(url)
        if _pf:
            existing = pf_link.lookup(db, _pf)
            if existing:
                return success_response(
                    {'listing': existing, 'already': True},
                    'العقار ده موجود بالفعل في النظام (متزامن من Property Finder) ✅')
        try:
            scraped = scrape_listing_from_url(url)
        except Exception as e:
            if _pf and '403' in str(e):
                logger.warning('استيراد إعلان Property Finder اتمنع (403): %s', url)
                return error_response(
                    'Property Finder مابيسمحش بسحب الإعلان من السيرفر مباشرة. '
                    'إعلانات الشركة بتتزامن مع النظام من حسابها على Property Finder — '
                    'لو ده إعلان جديد ولسه ماظهرش، ضيفه من «عقار جديد» أو كلّم الدعم يعمل مزامنة.', 422)
            raise

        row = {
            'title': scraped['title'],
            'description': scraped['description'],
            'property_type': scraped['property_type'],
            'listing_type': scraped['listing_type'],
            'price': scraped['price'],
            'currency': scraped['currency'],
            'area_sqft': scraped['area_sqft'],
            'bedrooms': scraped['bedrooms'],
            'bathrooms': scraped['bathrooms'],
            'location': scraped['location'] or scraped['building_name'] or 'Dubai',
            'building_name': scraped['building_name'] or None,
            'lat': scraped['lat'],
            'lng': scraped['lng'],
            'images': scraped['images'],
            'permit_number': scraped['permit_number'] or None,
            'reference_number': scraped['reference_number'] or None,
            'agent_id': request.user_id,
            'status': 'available'
        }

        data = db.table('listings').insert(row).execute()

        if not data.data:
            return error_response('فشل حفظ العقار في قاعدة البيانات')

        return success_response({'listing': data.data[0]}, 'تم استيراد العقار بنجاح وبدون إعلانات!', 201)
    except Exception as e:
        return error_response(f'حدث خطأ أثناء الاستيراد: {str(e)}', 500)


def generate_pf_xml(listings):
    import json

    # XML Header
    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml_str += '<list>\n'

    def get_offering_type(l_type, p_type):
        is_comm = str(p_type).lower() in ['office', 'retail', 'warehouse', 'commercial', 'land']
        if str(l_type).lower() == 'rent':
            return 'CR' if is_comm else 'RR'
        return 'CS' if is_comm else 'RS'

    def get_pf_property_type(p_type):
        mapping = {
            'apartment': 'AP',
            'villa': 'VH',
            'townhouse': 'TH',
            'penthouse': 'PH',
            'duplex': 'DP',
            'loft': 'LO',
            'office': 'OF',
            'retail': 'RE',
            'land': 'LA',
            'warehouse': 'WH'
        }
        return mapping.get(str(p_type).lower(), 'AP')

    # ═══════════════════════════════════════════════════════════
    #  تهريب قيم الـXML
    # ═══════════════════════════════════════════════════════════
    #  ⚠️ عيبين كانوا هنا:
    #
    #  ١. حقول كتير كانت بتتشابك **خام** من غير `cdata` ولا تهريب:
    #     `reference_number` و`permit_number` (اللي الموظف بيكتبهم
    #     بإيده) وإيميل وتليفون المندوب. قيمة فيها `</permit_number>`
    #     بتكسر الـXML كله — والتغذية دي بتروح لبروبرتي فايندر
    #     وبيوت، فعقار واحد بقيمة مشوّهة بيوقّع **كل** المخزون
    #     عندهم، مش صف واحد.
    #
    #  ٢. `cdata` كانت بتشيل `]]>` **مرة واحدة**. النص `]]]]>>`
    #     بعد الاستبدال بيبقى `]]>` — يعني الاستبدال نفسه بيرجّع
    #     المُنهي للحياة. لازم تكرار لحد ما تستقر.
    from xml.sax.saxutils import escape as _xml_escape

    def esc(value):
        """قيمة آمنة لعنصر XML عادي (& < > بيتحوّلوا لكيانات)."""
        if value is None:
            return ''
        return _xml_escape(str(value))

    def cdata(text):
        if not text:
            return ""
        clean_text = str(text).replace("<![CDATA[", "")
        # التكرار مقصود: استبدال واحد ممكن يكوّن `]]>` جديدة
        while "]]>" in clean_text:
            clean_text = clean_text.replace("]]>", "")
        return f"<![CDATA[{clean_text}]]>"

    for lst in listings:
        ref_num = lst.get('reference_number') or f"ALS-{lst.get('id')[:8].upper()}"
        xml_str += '  <property>\n'
        xml_str += f'    <reference_number>{esc(ref_num)}</reference_number>\n'
        xml_str += f'    <permit_number>{esc(lst.get("permit_number") or "")}</permit_number>\n'
        xml_str += f'    <offering_type>{get_offering_type(lst.get("listing_type"), lst.get("property_type"))}</offering_type>\n'
        xml_str += f'    <property_type>{get_pf_property_type(lst.get("property_type"))}</property_type>\n'
        xml_str += f'    <title>{cdata(lst.get("title"))}</title>\n'
        xml_str += f'    <description>{cdata(lst.get("description"))}</description>\n'
        xml_str += f'    <price>{esc(lst.get("price") or "")}</price>\n'
        xml_str += f'    <currency>{esc(lst.get("currency") or "AED")}</currency>\n'
        xml_str += f'    <size>{esc(lst.get("area_sqft") or "")}</size>\n'
        xml_str += f'    <bedroom>{esc(lst.get("bedrooms") or "0")}</bedroom>\n'
        xml_str += f'    <bathroom>{esc(lst.get("bathrooms") or "0")}</bathroom>\n'

        city = lst.get('city') or 'Dubai'
        district = lst.get('district') or lst.get('location') or 'Dubai'
        xml_str += f'    <city>{cdata(city)}</city>\n'
        xml_str += f'    <community>{cdata(district)}</community>\n'
        if lst.get('building_name'):
            xml_str += f'    <property_name>{cdata(lst.get("building_name"))}</property_name>\n'

        if lst.get('lat') is not None and lst.get('lng') is not None:
            xml_str += f'    <latitude>{esc(lst.get("lat"))}</latitude>\n'
            xml_str += f'    <longitude>{esc(lst.get("lng"))}</longitude>\n'

        furn_val = str(lst.get('furnished')).lower()
        furn_code = "0"
        if 'unfurnished' in furn_val:
            furn_code = "0"
        elif 'partly' in furn_val:
            furn_code = "2"
        elif 'furnished' in furn_val:
            furn_code = "1"
        xml_str += f'    <furnished>{furn_code}</furnished>\n'

        xml_str += f'    <parking>{esc(lst.get("parking_spots") or "0")}</parking>\n'

        agent = lst.get('agents') or {}
        agent_name = agent.get('full_name') or 'Al Saeb Real Estate'
        agent_email = agent.get('email') or 'info@al-saeb.ae'
        agent_phone = agent.get('phone') or '+97140000000'
        xml_str += '    <agent>\n'
        xml_str += f'      <name>{cdata(agent_name)}</name>\n'
        xml_str += f'      <email>{esc(agent_email)}</email>\n'
        xml_str += f'      <phone>{esc(agent_phone)}</phone>\n'
        xml_str += '    </agent>\n'

        xml_str += '    <images>\n'
        images = lst.get('images') or []
        if isinstance(images, str):
            try:
                images = json.loads(images)
            except Exception:
                images = []
        for img in images:
            if img:
                xml_str += f'      <image>{cdata(img)}</image>\n'
        xml_str += '    </images>\n'

        xml_str += '  </property>\n'

    xml_str += '</list>'
    return xml_str


FEED_TOKEN = os.getenv('FEED_TOKEN', '')


def _feed_denied():
    """
    تغذيات البوابات بترجّع كل الإعلانات ومعاها أسماء وإيميلات
    الموظفين. من غير توكن أي حد يقدر يسحب مخزونك وفريقك كامل.

    التحقق فاشل-مغلق عن قصد: لو FEED_TOKEN مش متظبط، التغذية
    بتتقفل بدل ما تفضل مكشوفة.
    """
    if not FEED_TOKEN:
        logger.error('FEED_TOKEN مش متظبط — تغذيات البوابات مقفولة')
        return Response('<error>feed disabled</error>', status=503,
                        mimetype='application/xml')
    token = request.args.get('token', '')
    if not hmac.compare_digest(token, FEED_TOKEN):
        return Response('<error>forbidden</error>', status=403,
                        mimetype='application/xml')
    if not _ip_rate_ok('feeds', max_per_min=12):
        return Response('<error>too many requests</error>', status=429,
                        mimetype='application/xml')
    return None


def _render_listings_feed():
    """الاتنين بيستخدموا نفس المولّد — الفرق في الاسم بس."""
    denied = _feed_denied()
    if denied is not None:
        return denied
    try:
        data = db.table('listings')\
            .select('*, agents:employees!listings_agent_id_fkey(full_name, email)')\
            .eq('status', 'available')\
            .execute()
        return Response(generate_pf_xml(data.data or []), mimetype='application/xml')
    except Exception:
        # التفاصيل تروح للّوج مش للعميل — كانت بتسرّب بنية القاعدة
        logger.exception('feed generation failed')
        return Response('<error>feed unavailable</error>', status=500,
                        mimetype='application/xml')


@app.route('/api/feeds/propertyfinder', methods=['GET'])
def feed_propertyfinder():
    """Property Finder XML Feed. محتاج ?token=FEED_TOKEN"""
    return _render_listings_feed()


@app.route('/api/feeds/bayut', methods=['GET'])
def feed_bayut():
    """Bayut XML Feed. محتاج ?token=FEED_TOKEN"""
    return _render_listings_feed()


# ==================== OWNERS ====================

# ==================== EXTERNAL SALES (وسطاء خارج الشركة) ====================
@app.route('/api/app/version', methods=['GET'])
def app_version():
    """آخر نسخة من تطبيق الأندرويد (OTA)."""
    try:
        import json as _json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_version.json'), encoding='utf-8') as _f:
            return success_response(_json.load(_f))
    except Exception:
        return success_response({'version_code': 1, 'version_name': '1.0', 'apk_url': None, 'notes': None, 'mandatory': False})


# ==================== LEAD POOL — أرشيف الليدز المشترك ====================

# ═══════════════════════════════════════════════════════════════════
#  قانون سقف الليدز المفتوحة
# ═══════════════════════════════════════════════════════════════════
#  الأرقام اللي القانون ده اتبنى عليها (يوليو ٢٠٢٦):
#    ٩,٦٢٩ ليد — منهم ٩,١٥٥ (٩٥٪) ملهمش صاحب
#    ٩ موظفين نشطين، ٥٣ ليد للواحد في المتوسط
#    ٣٧ تواصل حقيقي مع عميل في شهرين
#
#  التوزيع الجماعي (كله مرة واحدة) بيدّي ١,٠١٧ ليد للموظف — كومة
#  مستحيلة، والنتيجة إن حد مابيفتحهاش أصلاً. والعكس (سيبها في البول)
#  بيخلّي الليد ملوش صاحب، وليد ملوش صاحب محدش بيكلّمه.
#
#  القانون: الموظف بياخد دفعة، ومايقدرش ياخد دفعة جديدة غير لما
#  يقفل أو يحرّك اللي معاه. السقف بيخلق ضغط طبيعي على **التحريك**
#  مش على الاستلام.
#
#  "مفتوح" = متعيّن ليك ولسه في حالة شغّالة. المقفول (نجح/فشل/مرفوض)
#  مابيتحسبش، فالموظف اللي بيقفل بيفضّي مكان لنفسه.

LEAD_TERMINAL_STATUSES = ['closed_won', 'closed_lost', 'rejected']
LEAD_OPEN_CAP = _env_num('LEAD_OPEN_CAP', 100, int)


def _open_leads_count(user_id):
    """عدد الليدز المفتوحة المتعيّنة للموظف. -1 لو الحساب فشل."""
    try:
        res = db.table('leads').select('id', count='exact').eq(
            'assigned_to', user_id
        ).eq('is_active', True).not_.in_(
            'status', LEAD_TERMINAL_STATUSES
        ).limit(1).execute()
        return res.count if res.count is not None else len(res.data or [])
    except Exception as e:
        logger.warning('فشل حساب الليدز المفتوحة لـ%s: %s', user_id, e)
        return -1


@app.route('/api/lead-pool/capacity', methods=['GET'])
@require_auth
def lead_pool_capacity():
    """كام ليد مفتوح معايا وكام لسه أقدر آخد — الواجهة بتستخدمه قبل الاستلام."""
    open_now = _open_leads_count(request.user_id)
    if open_now < 0:
        return error_response('تعذّر حساب رصيدك — حاول تاني', 503)
    return success_response({
        'open': open_now,
        'cap': LEAD_OPEN_CAP,
        'remaining': max(LEAD_OPEN_CAP - open_now, 0),
    })


@app.route('/api/lead-pool', methods=['GET'])
@require_auth
def lead_pool_list():
    """الليدز المتاحة للجميع (غير مخصّصة لأي موظف). كل الموظفين يشوفوها."""
    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(int(request.args.get('per_page', 50)), 200)
        search = (request.args.get('search') or '').strip()

        start = (page - 1) * per_page

        # ─── الفرز ───
        # ⚠️ كان `created_at desc` مثبت. والشاشة دي بتتصفّح ٩٨٠٠+ ليد
        # عشان تختار منهم — يعني الترتيب الزمني بيوريك أحدث ليد
        # اتضاف، مش أحسن ليد موجود. الفرز بالتقييم هو اللي بيخلّي
        # الشاشة مفيدة أصلاً.
        #
        # `nullsfirst=False` مهمة: الليدز بلا تقييم لازم تنزل تحت،
        # وإلا الفرز التنازلي بيبدأ بـNULL في PostgreSQL.
        _SORTS = {
            'score':    ('lead_score', True),
            'newest':   ('created_at', True),
            'oldest':   ('created_at', False),
            'released': ('released_at', True),
        }
        sort_key = request.args.get('sort') or 'newest'
        sort_col, sort_desc = _SORTS.get(sort_key, _SORTS['newest'])

        # ─── فلتر «له اسم» ───
        # نص الأرشيف تقريباً ليدز `excel_import` بلا اسم — بتاخد نص
        # الشاشة وهي أقل حاجة تستاهل وقت المندوب.
        named = (request.args.get('named') or '').strip()

        def _build(cols):
            q = db.table('leads').select(cols, count='exact').is_(
                'assigned_to', 'null').eq('is_active', True)
            if search:
                q = q.or_(or_ilike(('name', 'phone', 'email'), search))
            for arg in ('status', 'source', 'quality'):
                if request.args.get(arg):
                    q = q.eq(arg, request.args[arg])
            if named == 'yes':
                q = q.not_.is_('name', 'null').neq('name', '')
            elif named == 'no':
                q = q.or_('name.is.null,name.eq.')

            # ⚠️ `nullsfirst=False` **مالهاش أي تأثير** في
            # postgrest-py 0.19.3: المكتبة بتضيف `.nullsfirst` لما
            # القيمة True، ومابتضيفش `.nullslast` أبداً. فالناتج
            # `order=lead_score.desc` وبس — وافتراض PostgreSQL مع
            # DESC هو NULLS FIRST.
            #
            # النتيجة كانت إن «الأعلى تقييماً» بيبدأ بالليدز اللي
            # **ملهاش تقييم** — أسوأ ترتيب ممكن لأهم فرز في الشاشة.
            # (اتأكدنا: كان بيرجّع [None, None, None] بدل [90,90,90].)
            #
            # بنكتب البند بإيدنا. `remove` قبل `add` عشان `.order()`
            # فوق كتبت القيمة الناقصة خلاص.
            q = q.order(sort_col, desc=sort_desc)
            _dir = 'desc' if sort_desc else 'asc'
            q.params = q.params.remove('order').add(
                'order', f'{sort_col}.{_dir}.nullslast')
            return q.range(start, start + per_page - 1)

        full = ('id, name, phone, email, status, source, quality, lead_score, budget, '
                'property_type, bedrooms, preferred_location, nationality, notes, '
                'created_at, released_at, released_by, projects(name)')
        minimal = ('id, name, phone, email, status, source, quality, lead_score, '
                   'notes, created_at, projects(name)')
        try:
            res = _build(full).execute()
        except Exception:
            # بعض الأعمدة الاختيارية ممكن تكون لسه مش مترحّلة — نرجع للأعمدة الأساسية
            res = _build(minimal).execute()

        return success_response({
            'leads': res.data or [],
            'total': res.count if res.count is not None else len(res.data or []),
            'page': page, 'per_page': per_page, 'sort': sort_key,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/lead-pool/claim', methods=['POST'])
@check_role(['admin', 'manager', 'owner'])
@rate_limit('pool_claim', max_per_min=30)
@audit_log('claim_leads_from_pool', 'lead')
def lead_pool_claim():
    """توزيع الليدز من الأرشيف — للمدير/الأدمن فقط، مش استلام ذاتي من المندوب."""
    try:
        body = request.get_json() or {}
        ids = body.get('lead_ids') or []
        if not ids:
            return error_response('اختر ليد واحد على الأقل', 400)
        if len(ids) > 100:
            return error_response('أقصى عدد 100 ليد في المرة الواحدة', 400)

        # ── سقف الليدز المفتوحة ──
        # الرسالة بتقول الأرقام بالظبط عشان الموظف يفهم إنه محتاج
        # يحرّك اللي معاه، مش إن النظام باظ.
        open_now = _open_leads_count(request.user_id)
        if open_now < 0:
            return error_response('تعذّر حساب رصيدك دلوقتي — حاول تاني', 503)
        remaining = LEAD_OPEN_CAP - open_now
        if remaining <= 0:
            return error_response(
                f'معاك {open_now} ليد مفتوح والسقف {LEAD_OPEN_CAP}. '
                f'اقفل أو حرّك اللي معاك الأول وبعدين خد جداد.', 409)
        if len(ids) > remaining:
            return error_response(
                f'معاك {open_now} ليد مفتوح — تقدر تاخد {remaining} بس '
                f'(السقف {LEAD_OPEN_CAP}). اختار {remaining} أو أقل.', 409)

        now = datetime.utcnow().isoformat()
        # الشرط `assigned_to is null` بيضمن إن اللي اتخصّص لحد تاني مش هيتاخد تاني
        res = db.table('leads').update({
            'assigned_to': request.user_id,
            'assigned_at': now,
            'released_at': None,
            'released_by': None,
        }).in_('id', ids).is_('assigned_to', 'null').eq('is_active', True).execute()

        claimed = res.data or []
        skipped = len(ids) - len(claimed)
        for ld in claimed:
            with quiet():
                db.table('lead_status_history').insert({
                    'lead_id': ld['id'], 'employee_id': request.user_id,
                    'old_status': ld.get('status'), 'new_status': ld.get('status'),
                    'reason': 'اتسحب من أرشيف الليدز',
                }).execute()

        msg = f'تم استلام {len(claimed)} ليد'
        if skipped:
            msg += f' — {skipped} كان محدش سبقك عليهم أو اتوزعوا بالفعل'
        return success_response({'claimed': len(claimed), 'skipped': skipped,
                                 'leads': claimed}, msg)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/lead-pool/release', methods=['POST'])
@require_auth
@audit_log('release_leads_to_pool', 'lead')
def lead_pool_release():
    """إرجاع ليدز للأرشيف — الموظف يرجّع بتاعه هو، والأدمن/المدير يرجّع أي ليد."""
    try:
        body = request.get_json() or {}
        ids = body.get('lead_ids') or []
        if not ids:
            return error_response('اختر ليد واحد على الأقل', 400)

        role = (db.table('employees').select('role').eq(
            'id', request.user_id).single().execute().data or {}).get('role')
        now = datetime.utcnow().isoformat()

        q = db.table('leads').update({
            'assigned_to': None, 'assigned_at': None,
            'released_at': now, 'released_by': request.user_id,
        }).in_('id', ids)
        if role not in ('admin', 'manager', 'owner'):
            q = q.eq('assigned_to', request.user_id)   # الموظف يرجّع بتاعه بس

        res = q.execute()
        released = res.data or []
        return success_response({'released': len(released)},
                                f'تم إرجاع {len(released)} ليد للأرشيف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/lead-pool/mine', methods=['GET'])
@require_auth
def lead_pool_mine():
    """الليدز اللي الموظف الحالي شايلها (عشان يرجّع منها للأرشيف)."""
    try:
        per_page = min(int(request.args.get('per_page', 100)), 300)

        def _mine(cols, order_col):
            return db.table('leads').select(cols, count='exact').eq(
                'assigned_to', request.user_id).eq('is_active', True).order(
                order_col, desc=True).limit(per_page)

        try:
            res = _mine('id, name, phone, status, source, quality, lead_score, budget, '
                        'property_type, assigned_at, created_at, projects(name)',
                        'assigned_at').execute()
        except Exception:
            res = _mine('id, name, phone, status, source, quality, lead_score, '
                        'created_at, projects(name)', 'created_at').execute()
        return success_response({'leads': res.data or [],
                                 'total': res.count if res.count is not None else len(res.data or [])})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== PERSONAL RECORDS (الملفات الشخصية والمستندات) ====================

# الحقول الحسّاسة — الأدمن بس يشوفها
_PR_SENSITIVE = {
    'passport_no', 'emirates_id_no', 'visa_no', 'labour_card_no',
    'basic_salary', 'allowances', 'commission_pct',
    'bank_name', 'iban', 'account_holder',
    'monthly_income', 'credit_note',
}

_PR_FIELDS = {
    'date_of_birth', 'nationality', 'gender', 'marital_status', 'address', 'personal_email',
    'emergency_name', 'emergency_phone', 'emergency_relation',
    'passport_no', 'passport_country', 'passport_issue', 'passport_expiry',
    'emirates_id_no', 'emirates_id_expiry',
    'visa_no', 'visa_type', 'visa_expiry', 'labour_card_no', 'labour_card_expiry',
    'hire_date', 'contract_type', 'contract_expiry',
    'basic_salary', 'allowances', 'commission_pct', 'bank_name', 'iban', 'account_holder',
    'monthly_income', 'employer_name', 'credit_note', 'notes',
}


# ══════════════════════════════════════════════════════════════
#  الموظف بيعبّي إيه عن نفسه؟
# ══════════════════════════════════════════════════════════════
#
# ⚠️ **الفلوس مش من ضمنها — عن قصد.**
#
# الجدول ده فيه `basic_salary` و`commission_pct` و`iban`. لو
# الموظف يعدّل ملفه كله، يبقى يقدر يكتب مرتبه ونسبة عمولته
# بإيده. ودي مش «بيانات شخصية» — دي بنود تعاقد الشركة بتحدّدها.
#
# والـIBAN أخطرهم: تغيير رقم الحساب هو **الطريق الكلاسيكي**
# لتحويل مرتب لحساب تاني. لو اتغيّر، لازم يبقى بقرار إداري
# متسجّل في `admin_audit_log` مش تعديل صامت من صاحب الحساب.
#
# الباقي كله بياناته هو فعلاً: ميلاده وجنسيته وعنوانه وجواز
# سفره وإقامته ومين يتصلوا بيه في الطوارئ.
_PR_SELF_FIELDS = {
    'date_of_birth', 'nationality', 'gender', 'marital_status',
    'address', 'personal_email',
    'emergency_name', 'emergency_phone', 'emergency_relation',
    'passport_no', 'passport_country', 'passport_issue', 'passport_expiry',
    'emirates_id_no', 'emirates_id_expiry',
    'visa_no', 'visa_type', 'visa_expiry',
    'labour_card_no', 'labour_card_expiry',
}

# الحقول اللي بيتقاس عليها «الملف مكتمل ولا لأ» — الأساسيات اللي
# الشركة محتاجاها فعلاً، مش كل خانة في الجدول.
_PR_REQUIRED = (
    'date_of_birth', 'nationality', 'address', 'personal_email',
    'emergency_name', 'emergency_phone',
)


def _pr_editable_fields(subject_type, subject_id):
    """الحقول اللي الشخص ده مسموح له يكتبها في الملف ده."""
    if _is_admin_user():
        return set(_PR_FIELDS)
    if subject_type == 'employee' and str(subject_id) == str(request.user_id):
        return set(_PR_SELF_FIELDS)
    return set()


def _pr_can_access(subject_type, subject_id):
    """الأدمن وصاحب الملف بس.

    - الأدمن: يشوف ويعدّل كل الملفات.
    - صاحب الملف (الموظف نفسه): يشوف ملفه كامل بما فيه الحقول الحسّاسة
      (دي بياناته هو) — لكن التعديل للأدمن فقط.
    - ملفات العملاء: الأدمن بس (العميل نفسه مالوش حساب على السيستم).
    أي حد تاني — بما فيهم المدير وموظف المبيعات المسؤول — ممنوع.

    بترجّع: (allowed, see_sensitive, can_edit)
    """
    if _is_admin_user():
        return True, True, True

    is_owner = (subject_type == 'employee'
                and str(subject_id) == str(request.user_id))
    if is_owner:
        # ⚠️ بقى **يعدّل** — قبل كده كان بيقرا وبس، والحفظ للأدمن
        # لوحده. النتيجة إن صف واحد بس في الجدول كله كان متعبّي:
        # مفيش موظف قدر يكتب بياناته، والأدمن مش هيقعد يكتب
        # بيانات ١٥ واحد بإيده. الحقول محصورة في `_PR_SELF_FIELDS`.
        return True, True, True

    # المدير بيشوف ملفات الفريق — **من غير الحسّاس**.
    #
    # حسين طلب إن التفاصيل تظهر للأدمن والمدير. بس `_PR_SENSITIVE`
    # فيه المرتبات والـIBAN وأرقام الجوازات، والمدير زميل مش إدارة
    # موارد بشرية. `_pr_strip` بتشيلها، فبيشوف البيانات المهنية
    # والشخصية والطوارئ من غير كشف مرتبات زمايله.
    if subject_type == 'employee' and _my_role() == 'manager':
        return True, False, False

    return False, False, False


def _pr_strip(rec, see_sensitive):
    """يشيل الحقول الحسّاسة لو مش مسموح بيها."""
    if see_sensitive or not rec:
        return rec
    return {k: v for k, v in rec.items() if k not in _PR_SENSITIVE}


@app.route('/api/personal-records/<subject_type>/<subject_id>', methods=['GET'])
@require_auth
def get_personal_record(subject_type, subject_id):
    """ملف شخصي (موظف أو عميل) + المستندات المرفوعة."""
    if subject_type not in ('employee', 'lead'):
        return error_response('نوع غير صحيح', 400)
    allowed, see_sensitive, can_edit = _pr_can_access(subject_type, subject_id)
    if not allowed:
        return error_response('غير مصرّح — الملف الشخصي متاح لصاحبه وللأدمن فقط', 403)
    try:
        col = 'employee_id' if subject_type == 'employee' else 'lead_id'
        rows = db.table('personal_records').select('*').eq(col, subject_id).limit(1).execute().data or []
        rec = _pr_strip(rows[0] if rows else None, see_sensitive)

        docs = []
        with quiet():
            docs = db.table('documents').select(
                'id, title, file_url, file_name, mime_type, file_size, category, uploaded_at'
            ).eq('entity_type', subject_type).eq('entity_id', subject_id).is_(
                'deleted_at', 'null').order('uploaded_at', desc=True).execute().data or []

        # التوقيع بعد _pr_can_access — اللي مش مصرّحله وصل 403 خلاص
        # وبعد كده بوابة التنزيل العامة (أدمن/أونر بس) — شوف
        # _gate_document_download.
        for d in docs:
            _gate_document_download(d)

        # ⚠️ الواجهة محتاجة تعرف **أنهي حقول** تتعدّل مش «تتعدّل
        # ولا لأ». الموظف بيعدّل بياناته الشخصية ومايعدّلش مرتبه،
        # فبوليان واحد مايوصّلش المعنى ده — والخانة اللي بتقبل
        # الكتابة وبعدين السيرفر يرفضها أسوأ من خانة مقفولة.
        editable = sorted(_pr_editable_fields(subject_type, subject_id))
        filled = sum(1 for k in _PR_REQUIRED if (rec or {}).get(k))
        return success_response({'record': rec, 'documents': docs,
                                 'is_admin': see_sensitive,
                                 'can_edit': can_edit,
                                 'editable_fields': editable,
                                 'completeness': {
                                     'filled': filled,
                                     'total': len(_PR_REQUIRED),
                                     'missing': [k for k in _PR_REQUIRED
                                                 if not (rec or {}).get(k)],
                                 }})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/personal-records/<subject_type>/<subject_id>', methods=['PUT'])
@require_auth
@audit_log('personal_record_update', 'user')
def upsert_personal_record(subject_type, subject_id):
    """
    إنشاء/تحديث الملف الشخصي.

    الأدمن بيعدّل أي ملف كامل. الموظف بيعدّل **ملفه هو** وفي
    حدود `_PR_SELF_FIELDS` — من غير المرتب والعمولة والحساب البنكي.

    ⚠️ الفلترة بتحصل على السيرفر مش بالاعتماد على إن الواجهة
      عطّلت الخانة: أي حد يقدر يبعت الطلب من غير الواجهة أصلاً.
    """
    if subject_type not in ('employee', 'lead'):
        return error_response('نوع غير صحيح', 400)

    editable = _pr_editable_fields(subject_type, subject_id)
    if not editable:
        return error_response('غير مصرّح لك بتعديل الملف ده', 403)

    try:
        body = request.get_json() or {}
        col = 'employee_id' if subject_type == 'employee' else 'lead_id'
        updates = {}
        rejected = []
        for k, v in body.items():
            if k in editable:
                updates[k] = (v if v not in ('', None) else None)
            elif k in _PR_FIELDS:
                rejected.append(k)

        # ⚠️ الرفض بيتقال **بصوت**. لو سكتنا، الموظف يعدّل مرتبه
        # ويشوف «اتحفظ ✅» ويفتكره اتحفظ فعلاً — والرقم زي ما هو.
        # نجاح كاذب أسوأ من رفض واضح.
        if rejected and not updates:
            return error_response(
                f'الحقول دي بتتظبط من الإدارة مش منك: {", ".join(rejected[:4])}',
                403)
        updates['updated_at'] = datetime.utcnow().isoformat()

        existing = db.table('personal_records').select('id').eq(col, subject_id).limit(1).execute().data or []
        if existing:
            db.table('personal_records').update(updates).eq('id', existing[0]['id']).execute()
        else:
            updates.update({'subject_type': subject_type, col: subject_id,
                            'created_by': request.user_id})
            db.table('personal_records').insert(updates).execute()
        return success_response({}, 'تم الحفظ')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/me/profile-status', methods=['GET'])
@require_auth
def my_profile_status():
    """
    ملفي الشخصي مكتمل ولا ناقص؟ — بيغذّي اللافتة في «حسابي».

    خفيف عن قصد: بينده في كل تحميل للوحة، فبيقرا صف واحد بس
    وبيرجّع أرقام مش الملف كله (البيانات الحسّاسة مالهاش لزمة هنا).
    """
    try:
        rows = db.table('personal_records').select(
            ', '.join(_PR_REQUIRED)).eq(
            'employee_id', request.user_id).limit(1).execute().data or []
        rec = rows[0] if rows else {}
    except Exception as e:
        app.logger.warning('فحص اكتمال الملف فشل: %s', e)
        # ⚠️ الفشل **مايطلّعش لافتة**. لافتة «كمّل بياناتك» لواحد
        # مكمّلها فعلاً بتخلّيه يتجاهل اللافتات كلها بعد كده.
        return success_response({'complete': True, 'missing': [], 'error': True})

    missing = [k for k in _PR_REQUIRED if not rec.get(k)]
    return success_response({
        'complete': not missing,
        'missing': missing,
        'filled': len(_PR_REQUIRED) - len(missing),
        'total': len(_PR_REQUIRED),
    })


@app.route('/api/admin/announce-profile', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('announce_profile')
@rate_limit('announce_profile', max_per_min=2)
def announce_profile_completion():
    """
    منشور لكل الموظفين: «كمّل بياناتك».

    ⚠️ بيروح لللي **ناقصين** بس. إشعار لواحد مكمّل بياناته
    بيعلّمه إن الإشعارات دي مالهاش لازمة، وبعد كده بيتجاهل
    اللي مهم. والحد ٢ في الدقيقة عشان مايتبعتش ١٠ مرات.
    """
    try:
        emps = db.table('employees').select('id, full_name').eq(
            'is_active', True).limit(500).execute().data or []
        ids = [e['id'] for e in emps if e.get('id')]
        if not ids:
            return success_response({'sent': 0}, 'مفيش موظفين نشطين')

        done = set()
        with quiet():
            rows = db.table('personal_records').select(
                'employee_id, ' + ', '.join(_PR_REQUIRED)).in_(
                'employee_id', ids).limit(1000).execute().data or []
            for r in rows:
                if all(r.get(k) for k in _PR_REQUIRED):
                    done.add(r['employee_id'])

        targets = [i for i in ids if i not in done]
        if not targets:
            return success_response({'sent': 0}, 'كل الموظفين مكمّلين بياناتهم ✅')

        with quiet():
            db.table('activity_feed').insert([{
                'employee_id': i,
                'event_type': 'profile_reminder',
                'title': '🗂️ كمّل بياناتك الشخصية',
                'message': 'افتح «حسابي» واملا تاريخ ميلادك وجنسيتك وعنوانك وبيانات الطوارئ.',
                'icon': '🗂️', 'is_public': False, 'metadata': {},
            } for i in targets]).execute()

        for i in targets:
            with quiet():
                send_push_to_employee(
                    i, '🗂️ كمّل بياناتك',
                    'محتاجين تاريخ ميلادك وجنسيتك وعنوانك وبيانات الطوارئ.',
                    '/admin#my-account')

        return success_response({'sent': len(targets),
                                 'already_done': len(done)},
                                f'اتبعت لـ{len(targets)} موظف ✅')
    except Exception as e:
        return error_response(f'فشل إرسال المنشور: {e}', 500)


@app.route('/api/personal-records/expiring', methods=['GET'])
@check_role(['admin'])
def expiring_documents():
    """المستندات اللي هتنتهي خلال X يوم (افتراضي 30) — أو منتهية بالفعل."""
    try:
        from datetime import date
        days = int(request.args.get('days', 30))
        today = date.today()
        limit_date = (today + timedelta(days=days)).isoformat()
        # ⚠️ `employees(full_name)` لوحدها **غامضة**: الجدول فيه علاقتين
        # بـemployees — `employee_id` (صاحب الملف) و`created_by` (مين
        # أنشأه). PostgREST مش بيخمّن، بيرمي خطأ والمسار كان بيرجّع 500
        # على طول. `!employee_id` بيحدد العلاقة المقصودة صراحةً.
        try:
            rows = db.table('personal_records').select(
                '*, employees!employee_id(full_name), leads(name)'
            ).limit(2000).execute().data or []
        except Exception as e:
            # لو صيغة التحديد مش مدعومة في نسخة PostgREST، نجيب الصفوف
            # من غير أسماء بدل ما الشاشة تقع بالكامل.
            logger.warning('expiring: تعذّر الربط بالأسماء (%s) — بنكمل من غيرها', e)
            rows = db.table('personal_records').select('*').limit(2000).execute().data or []
        fields = [
            ('passport_expiry', 'جواز السفر', '🛂'),
            ('emirates_id_expiry', 'الهوية الإماراتية', '🪪'),
            ('visa_expiry', 'الإقامة', '📄'),
            ('labour_card_expiry', 'بطاقة العمل', '💼'),
            ('contract_expiry', 'العقد', '📝'),
        ]
        out = []
        for r in rows:
            who = ((r.get('employees') or {}).get('full_name')
                   or (r.get('leads') or {}).get('name') or '—')
            for f, label, icon in fields:
                d = r.get(f)
                if not d:
                    continue
                ds = str(d)[:10]
                # ⚠️ سنة اتكتبت بشكل غلط (زي "0030-08-07" بدل
                # "2030-08-07") بتحسب فرق أيام بالآلاف وتظهر «منتهي
                # من 729047 يوم». مش تاريخ فاضي — تاريخ فاسد، وبردو
                # مايستاهلش يوصل للمستخدم كأنه حقيقي.
                try:
                    parsed = date.fromisoformat(ds)
                except ValueError:
                    logger.warning('تاريخ مستند غير صالح (%s) في personal_records %s.%s',
                                    ds, r.get('id'), f)
                    continue
                if parsed.year < 1900 or parsed.year > 2200:
                    logger.warning('سنة غير معقولة (%s) في personal_records %s.%s',
                                    ds, r.get('id'), f)
                    continue
                if ds <= limit_date:
                    left = (parsed - today).days
                    out.append({
                        'subject_type': r.get('subject_type'),
                        'subject_id': r.get('employee_id') or r.get('lead_id'),
                        'name': who, 'doc': label, 'icon': icon,
                        'expiry': ds, 'days_left': left,
                        'expired': left < 0,
                    })
        out.sort(key=lambda x: x['days_left'])
        return success_response({'expiring': out, 'count': len(out),
                                 'expired_count': sum(1 for x in out if x['expired'])})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== OFF-PLAN PROJECTS ====================

@app.route('/api/developers', methods=['GET'])
@require_auth
def get_developers():
    try:
        # ⚠️ `slim` مش رفاهية: القايمة كاملة ٣٠٠ كيلوبايت (٣٩١ مطوّر
        # بكل الخانات — description و logo_url و…)، وشاشة الليدز
        # بتنده عليها عشان تملّي `<datalist>` **بالاسم بس**. باقي
        # الخانات كانت بتتنقل على الشبكة وتتحلّل في المتصفح وترمى.
        cols = 'id, name' if request.args.get('slim') else '*'
        q = db.table('developers').select(cols).order('name')
        search = request.args.get('search', '').strip()
        if search:
            q = q.ilike('name', f'%{search}%')
        return success_response({'developers': q.execute().data})
    except Exception:
        return success_response({'developers': []})


@app.route('/api/developers/<dev_id>/commission-rate', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('set_developer_commission_rate', 'developer')
def set_developer_commission_rate(dev_id):
    """نسبة العمولة الافتراضية المتفق عليها مع المطوّر — الأدمن والمدير بس."""
    try:
        body = request.get_json() or {}
        rate = body.get('rate')
        if rate is None or float(rate) < 0 or float(rate) > 100:
            return error_response('النسبة لازم تكون رقم بين 0 و100', 400)
        data = db.table('developers').update({
            'default_commission_rate': float(rate),
            'commission_rate_set_by': request.user_id,
            'commission_rate_updated_at': datetime.utcnow().isoformat(),
        }).eq('id', dev_id).execute()
        if not data.data:
            return error_response('المطوّر مش موجود', 404)
        return success_response({'developer': data.data[0]}, 'اتحفظت النسبة ✅')
    except (TypeError, ValueError):
        return error_response('النسبة لازم تكون رقم', 400)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/offplan', methods=['GET'])
@require_auth
def get_offplan():
    try:
        q = db.table('offplan_projects').select('*').order('created_at', desc=True)
        status = request.args.get('status')
        search = request.args.get('search', '').strip()
        if status:
            q = q.eq('status', status)
        if search:
            q = q.or_(or_ilike(('name', 'developer', 'location'), search))
        data = q.execute()
        return success_response({'projects': data.data})
    except Exception:
        return success_response({'projects': []})


@app.route('/api/offplan', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_offplan():
    try:
        body = request.get_json()
        if not body or not body.get('name'):
            return error_response('Name is required')
        # Auto-geocode offplan
        _oloc = body.get('location') or ''
        _olat = body.get('lat'); _olng = body.get('lng')
        if _oloc and not _olat:
            _olat, _olng = geocode_location(_oloc, body.get('city', 'Dubai'))

        row = {
            'name':          body['name'],
            'developer':     body.get('developer'),
            'location':      body.get('location'),
            'lat':           _olat,
            'lng':           _olng,
            'total_units':   body.get('total_units'),
            'handover_date': body.get('handover_date'),
            'price_from':    body.get('price_from'),
            'price_to':      body.get('price_to'),
            'status':        body.get('status', 'upcoming'),
            'description':   body.get('description'),
            'city':          body.get('city'),
            'sold_units':    body.get('sold_units') or 0,
            'amenities':     body.get('amenities') or [],
            'brochure_url':  body.get('brochure_url'),
            'images':        body.get('images') or [],
        }
        data = db.table('offplan_projects').insert(row).execute()
        return success_response({'project': data.data[0] if data.data else {}}, 'Off-plan project created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/offplan/<project_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_offplan(project_id):
    try:
        body = request.get_json()
        allowed = ['name', 'developer', 'location', 'city', 'total_units', 'sold_units',
                   'handover_date', 'price_from', 'price_to', 'status', 'description', 'images', 'lat', 'lng',
                   'amenities', 'brochure_url']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('offplan_projects').update(updates).eq('id', project_id).execute()
        return success_response({'project': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== LEAD ROTATION ====================

@app.route('/api/rotation-rules', methods=['GET'])
@check_role(['admin', 'manager'])
def get_rotation_rules():
    try:
        data = db.table('lead_rotation_rules').select('*').order('created_at', desc=True).execute()
        return success_response({'rules': data.data})
    except Exception:
        return success_response({'rules': []})


@app.route('/api/rotation-rules', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('create_rotation_rule', 'rotation')
def create_rotation_rule():
    try:
        body = request.get_json()
        if not body or not body.get('name'):
            return error_response('Name is required')
        row = {
            'name':    body['name'],
            'method':  body.get('method', 'round_robin'),
            'agents':  body.get('agents', []),
            'active':  True,
        }
        data = db.table('lead_rotation_rules').insert(row).execute()
        return success_response({'rule': data.data[0] if data.data else {}}, 'Rule created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/rotation-rules/<rule_id>', methods=['PATCH'])
@check_role(['admin', 'manager'])
def update_rotation_rule(rule_id):
    try:
        body = request.get_json()
        allowed = ['name', 'method', 'agents', 'active', 'source_filter']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('lead_rotation_rules').update(updates).eq('id', rule_id).execute()
        return success_response({'rule': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/rotation-rules/<rule_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_rotation_rule', 'rotation')
def delete_rotation_rule(rule_id):
    try:
        db.table('lead_rotation_rules').delete().eq('id', rule_id).execute()
        return success_response({}, 'Rule deleted')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/rotation/assign', methods=['POST'])
@check_role(['admin', 'manager'])
@rate_limit('rotation_assign', max_per_min=10)
def rotation_assign_lead():
    """Auto-assign a lead using active rotation rules."""
    try:
        body = request.get_json()
        lead_id = body.get('lead_id')
        if not lead_id:
            return error_response('lead_id required')

        rules = db.table('lead_rotation_rules').select('*').eq('active', True).execute()
        if not rules.data:
            return error_response('No active rotation rules')

        rule = rules.data[0]
        agents = rule.get('agents', [])
        if not agents:
            return error_response('No agents in rotation rule')

        method = rule.get('method', 'round_robin')
        idx = rule.get('current_index', 0) % len(agents)

        if method == 'round_robin':
            agent_id = agents[idx]
            db.table('lead_rotation_rules').update({'current_index': idx + 1}).eq('id', rule['id']).execute()
        elif method == 'random':
            import random
            agent_id = random.choice(agents)
        else:
            agent_id = agents[idx]

        db.table('leads').update({'assigned_to': agent_id}).eq('id', lead_id).execute()
        # 🔔 إشعار للموظف اللي اتعين له الليد
        with quiet():
            ld_info = db.table('leads').select('name, phone').eq('id', lead_id).single().execute()
            notify_lead_assigned(agent_id, (ld_info.data or {}).get('name'),
                                 (ld_info.data or {}).get('phone'), lead_id)
        return success_response({'assigned_to': agent_id, 'rule': rule['name']})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== WORKFLOWS & APPROVALS ====================

@app.route('/api/workflows', methods=['GET'])
@require_auth
def get_workflows():
    try:
        status = request.args.get('status')
        q = db.table('workflows').select(
            '*, requester:employees!workflows_requested_by_fkey(full_name), approver:employees!workflows_approved_by_fkey(full_name)'
        ).order('created_at', desc=True).limit(50)
        if status:
            q = q.eq('status', status)
        data = q.execute()
        return success_response({'workflows': data.data})
    except Exception:
        return success_response({'workflows': []})


@app.route('/api/workflows', methods=['POST'])
@require_auth
def create_workflow():
    try:
        body = request.get_json()
        row = {
            'type':          body.get('type', 'general'),
            'entity_id':     body.get('entity_id'),
            'entity_type':   body.get('entity_type'),
            'requested_by':  request.user_id,
            'notes':         body.get('notes'),
        }
        data = db.table('workflows').insert(row).execute()
        return success_response({'workflow': data.data[0] if data.data else {}}, 'Workflow created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


def _notify_download_requester(wf, approved):
    """يبلّغ الأدمن اللي طلب التنزيل إن الأونر ردّ — يقدر يجرّب يفتح
    المستند تاني (أو /api/documents/<id>/request-download) وياخده."""
    requester = wf.get('requested_by')
    if not requester:
        return
    with quiet():
        title = ('✅ اتوافق على طلب تنزيلك — جرّب تاني'
                  if approved else '❌ اتراض طلب تنزيلك')
        db.table('activity_feed').insert({
            'employee_id': requester, 'event_type': 'document_download_response',
            'title': title, 'message': wf.get('notes') or '', 'icon': '📄',
            'is_public': False, 'metadata': {'workflow_id': wf.get('id')},
        }).execute()
        send_push_to_employee(requester, title, wf.get('notes') or '')


@app.route('/api/workflows/<wf_id>/approve', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('approve_workflow', 'workflow')
def approve_workflow(wf_id):
    try:
        wf = db.table('workflows').select('*').eq('id', wf_id).single().execute().data
        if not wf:
            return error_response('الطلب مش موجود', 404)
        # ⚠️ طلبات تنزيل المستندات موافقتها للأونر بس — حتى لو نفس
        # المسار العام مفتوح لـadmin/manager لأنواع الـworkflow التانية.
        if wf.get('type') == 'document_download' and _my_role() != 'owner':
            return error_response('الأونر بس يقدر يوافق على طلبات تنزيل المستندات', 403)
        data = db.table('workflows').update({
            'status': 'approved',
            'approved_by': request.user_id,
            'responded_at': datetime.utcnow().isoformat(),
        }).eq('id', wf_id).execute()
        if wf.get('type') == 'document_download':
            _notify_download_requester(wf, approved=True)
        return success_response({'workflow': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/workflows/<wf_id>/reject', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('reject_workflow', 'workflow')
def reject_workflow(wf_id):
    try:
        body = request.get_json(silent=True) or {}
        wf = db.table('workflows').select('*').eq('id', wf_id).single().execute().data
        if not wf:
            return error_response('الطلب مش موجود', 404)
        if wf.get('type') == 'document_download' and _my_role() != 'owner':
            return error_response('الأونر بس يقدر يرفض طلبات تنزيل المستندات', 403)
        data = db.table('workflows').update({
            'status': 'rejected',
            'approved_by': request.user_id,
            'responded_at': datetime.utcnow().isoformat(),
            'response_notes': body.get('notes', ''),
        }).eq('id', wf_id).execute()
        if wf.get('type') == 'document_download':
            _notify_download_requester(wf, approved=False)
        return success_response({'workflow': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== KPI INSIGHTS ====================

# ═══════════════════════════════════════════════════════════════
#  التارجت الشهري لكل موظف
# ═══════════════════════════════════════════════════════════════
#
# المقاييس الأربعة اللي حسين طلبها. الأسماء دي بتتخزن في
# `kpi_targets.metric` وبتترجم لمصدر الإنجاز الفعلي تحت.
TARGET_METRICS = {
    'meetings':   'ميتنجز',
    'deals':      'صفقات',
    'calls':      'مكالمات',
    'commission': 'عمولة',
}


def _month_bounds(now=None):
    """أول الشهر الحالي وأول اللي بعده — UTC زي باقي النظام."""
    now = now or datetime.utcnow()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        nxt = start.replace(year=start.year + 1, month=1)
    else:
        nxt = start.replace(month=start.month + 1)
    return start, nxt


def _achieved_this_month(employee_ids):
    """
    الإنجاز الفعلي للشهر الحالي لكل موظف.

    ⚠️ **الميتنجز بتتعدّ من `actions_log` مش من حالة الليد.**

    حالة الليد بتقول «فيه ميتنج دلوقتي». لو العميل اتحرّك بعدها
    لـ`negotiation`، الحالة بتتغيّر والميتنج بيختفي من العدّ —
    يعني المندوب الشاطر اللي بيحرّك عملاءه للمرحلة اللي بعدها
    كان هيبان أقل من اللي واقف مكانه. سجل الأفعال بيقول «اتعمل
    ميتنج يوم كذا» وده اللي بيتقاس عليه التارجت.

    استعلام واحد لكل مصدر — مش واحد لكل موظف.
    """
    start, nxt = _month_bounds()
    since, until = start.isoformat(), nxt.isoformat()
    ids = [i for i in (employee_ids or []) if i]
    out = {i: {k: 0.0 for k in TARGET_METRICS} for i in ids}
    if not ids:
        return out

    # ── الأفعال: ميتنجز + مكالمات + صفقات ──
    #
    # ⚠️ الفلترة على **نوع الفعل في الاستعلام نفسه**.
    #
    # النسخة الأولى كانت بتسحب كل أفعال الشهر وترمي أغلبها هنا.
    # في بيانات النهاردة ده ٥٥ صف من ٧٠٠ — يعني ٩٢٪ من اللي
    # اتسحب اترمى. والأخطر إن السقف ٢٠,٠٠٠: السيستم معمول
    # لـ١٠٠–١٠٠٠ ليد في اليوم، وفريق شغّال بيعدّي الرقم ده في
    # شهر بسهولة (ملاحظات + تغيير حالة + بصمات حضور).
    #
    # ولو عدّاه، الصفوف الزيادة بتتقص **في صمت** والتارجت يقول
    # «٣ ميتنجز» والحقيقة ١٢ — رقم غلط في تقييم موظف، ومحدش
    # يعرف إن فيه حاجة اتقصّت.
    KIND = {'meeting_booked': 'meetings', 'call_made': 'calls',
            'deal_closed': 'deals'}
    ACT_LIMIT = 20000
    try:
        acts = db.table('actions_log').select('employee_id, action').in_(
            'employee_id', ids).in_('action', list(KIND)).gte(
            'created_at', since).lt('created_at', until).limit(
            ACT_LIMIT).execute()
        rows = getattr(acts, 'data', None) or []
        # ولو حصل ووصلنا للسقف رغم الفلترة — نقولها بدل ما نكذب
        if len(rows) >= ACT_LIMIT:
            app.logger.error(
                'التارجت: عدد الأفعال وصل السقف (%s) — الأرقام ناقصة',
                ACT_LIMIT)
        for r in rows:
            key = KIND.get(r.get('action'))
            eid = r.get('employee_id')
            if key and eid in out:
                out[eid][key] += 1
    except Exception as e:
        app.logger.warning('التارجت: عدّ الأفعال فشل: %s', e)

    # ── الصفقات من الليدز كمان ──
    #
    # `deal_closed` مش دايماً بيتكتب في `actions_log` (الاستيراد
    # والتحويلات القديمة)، فبناخد **الأكبر** من المصدرين — عدّ
    # ناقص في التارجت أسوأ من تكرار.
    try:
        won = db.table('leads').select('assigned_to').in_(
            'assigned_to', ids).eq('status', 'closed_won').gte(
            'updated_at', since).lt('updated_at', until).limit(20000).execute()
        by_lead = {}
        for r in (getattr(won, 'data', None) or []):
            eid = r.get('assigned_to')
            if eid in out:
                by_lead[eid] = by_lead.get(eid, 0) + 1
        for eid, n in by_lead.items():
            out[eid]['deals'] = max(out[eid]['deals'], n)
    except Exception as e:
        app.logger.warning('التارجت: عدّ الصفقات فشل: %s', e)

    # ── العمولة ──
    try:
        txns = db.table('transactions').select(
            'agent_id, commission_amount').in_('agent_id', ids).gte(
            'created_at', since).lt('created_at', until).limit(5000).execute()
        for r in (getattr(txns, 'data', None) or []):
            eid = r.get('agent_id')
            if eid in out:
                out[eid]['commission'] += float(r.get('commission_amount') or 0)
    except Exception as e:
        app.logger.warning('التارجت: عدّ العمولات فشل: %s', e)

    return out


@app.route('/api/staff/targets', methods=['GET'])
@check_role(['admin', 'manager'])
def list_staff_targets():
    """الفريق + تاريخ التعيين + تارجتات الشهر + الإنجاز الفعلي."""
    try:
        emps = db.table('employees').select(
            'id, full_name, email, role, title, job_title, phone, hire_date, is_active'
        ).eq('is_active', True).order('full_name').limit(500).execute()
        people = getattr(emps, 'data', None) or []
        ids = [p['id'] for p in people if p.get('id')]

        targets = {}
        try:
            rows = db.table('kpi_targets').select(
                'agent_id, metric, target_value').eq(
                'period', 'monthly').in_('agent_id', ids).limit(5000).execute()
            for r in (getattr(rows, 'data', None) or []):
                targets.setdefault(r['agent_id'], {})[r['metric']] = float(
                    r.get('target_value') or 0)
        except Exception as e:
            app.logger.warning('قراءة التارجتات فشلت: %s', e)

        achieved = _achieved_this_month(ids)

        # ── مين عبّى بياناته ومين لأ ──
        #
        # ⚠️ استعلام واحد للفريق كله، وبيجيب **الحقول المطلوبة
        # بس** — مش الملف. الجدول ده فيه مرتبات وحسابات بنكية
        # وأرقام جوازات، ومحدش محتاجها هنا: السؤال هو «عبّى ولا
        # لأ» مش «إيه اللي كتبه». سحب بيانات مالهاش لزمة في رد
        # بيتبعت لكل مدير هو تسريب مستني يحصل.
        prof = {}
        try:
            rows = db.table('personal_records').select(
                'employee_id, ' + ', '.join(_PR_REQUIRED)).in_(
                'employee_id', ids).limit(1000).execute().data or []
            for r in rows:
                miss = [k for k in _PR_REQUIRED if not r.get(k)]
                prof[r['employee_id']] = {
                    'filled': len(_PR_REQUIRED) - len(miss),
                    'total': len(_PR_REQUIRED),
                    'missing': miss,
                    'complete': not miss,
                }
        except Exception as e:
            app.logger.warning('قراءة اكتمال الملفات فشلت: %s', e)

        for p in people:
            p['targets'] = targets.get(p['id'], {})
            p['achieved'] = achieved.get(p['id'], {})
            # اللي مالوش صف أصلاً = مابدأش — مش «مكتمل»
            p['profile'] = prof.get(p['id'], {
                'filled': 0, 'total': len(_PR_REQUIRED),
                'missing': list(_PR_REQUIRED), 'complete': False,
            })

        return success_response({'staff': people,
                                 'metrics': TARGET_METRICS,
                                 'roles': list(VALID_ROLES)})
    except Exception as e:
        return error_response(f'فشل جلب بيانات الفريق: {e}', 500)


@app.route('/api/staff/<user_id>/targets', methods=['PUT'])
@check_role(['admin', 'manager'])
@audit_log('staff_targets_update', target_type='employee')
def set_staff_targets(user_id):
    """
    حفظ تارجتات الشهر لموظف.

    الحفظ upsert على (agent_id, metric, period) — من غير المفتاح
    الفريد ده كل ضغطة حفظ كانت هتزوّد صف جديد، والقراءة تاخد
    واحد عشوائي منهم.
    """
    body = request.get_json(silent=True) or {}
    bad = [k for k in body if k not in TARGET_METRICS]
    if bad:
        return error_response(f'مقياس غير معروف: {bad[0]}', 400)

    start, nxt = _month_bounds()
    saved = {}
    for metric, raw in body.items():
        try:
            value = float(raw or 0)
        except (TypeError, ValueError):
            return error_response(f'قيمة «{metric}» لازم تكون رقم', 400)
        if value < 0:
            return error_response('التارجت مايكونش بالسالب', 400)
        try:
            db.table('kpi_targets').upsert({
                'agent_id': user_id, 'metric': metric,
                'target_value': value, 'period': 'monthly',
                'start_date': start.date().isoformat(),
                'end_date': nxt.date().isoformat(),
            }, on_conflict='agent_id,metric,period').execute()
            saved[metric] = value
        except Exception as e:
            return error_response(f'فشل حفظ «{metric}»: {e}', 500)

    return success_response({'targets': saved}, 'اتحفظ ✅')


@app.route('/api/kpi', methods=['GET'])
@check_role(['admin', 'manager'])
def get_kpi():
    try:
        now = datetime.utcnow()
        month_start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()

        # Monthly deals
        try:
            deals = db.table('leads').select('id', count='exact').eq('status', 'closed_won').gte('updated_at', month_start).execute()
            monthly_deals = deals.count or 0
        except Exception:
            monthly_deals = 0

        # Monthly revenue from transactions
        try:
            txns = db.table('transactions').select('amount').gte('created_at', month_start).execute()
            monthly_revenue = sum(float(t.get('amount', 0) or 0) for t in (txns.data or []))
        except Exception:
            monthly_revenue = 0

        # Conversion rate
        try:
            total_leads = db.table('leads').select('id', count='exact').gte('created_at', month_start).execute()
            total_count = total_leads.count or 1
            conversion_rate = round(monthly_deals / total_count * 100, 1) if total_count > 0 else 0
        except Exception:
            conversion_rate = 0

        # Team performance
        try:
            # نفس باج الدور: 'agent' مش قيمة صالحة — الودجت كان فاضي دايماً
            team = db.table('employees').select('full_name, total_deals, total_xp').eq('role', 'sales_agent').order('total_deals', desc=True).limit(10).execute()
            team_performance = [{'name': t['full_name'], 'deals': t.get('total_deals', 0)} for t in (team.data or [])]
        except Exception:
            team_performance = []

        # KPI Targets
        try:
            targets = db.table('kpi_targets').select('*').eq('period', 'monthly').execute()
            # ⚠️ `metric` متخزّن بالإنجليزي (deals/calls/...) — نفس
            # مفتاح TARGET_METRICS فوق. من غير الترجمة هنا كان بيوصل
            # للواجهة خام، فكارت «أهداف الشهر» كان بيعرض كلمات
            # إنجليزي جوّه شاشة عربي بالكامل.
            targets_data = [
                {**row, 'metric': TARGET_METRICS.get(row.get('metric'), row.get('metric'))}
                for row in (targets.data or [])
            ]
        except Exception:
            targets_data = []

        return success_response({
            'kpis': {
                'monthly_deals': monthly_deals,
                'monthly_revenue': monthly_revenue,
                'conversion_rate': conversion_rate,
                'avg_close_days': 0,
            },
            'team_performance': team_performance,
            'targets': targets_data,
        })
    except Exception:
        return success_response({
            'kpis': {'monthly_deals': 0, 'monthly_revenue': 0, 'conversion_rate': 0, 'avg_close_days': 0},
            'team_performance': [],
            'targets': [],
        })


# ==================== CUSTOM FIELDS ====================

@app.route('/api/custom-fields', methods=['GET'])
@require_auth
def get_custom_fields():
    try:
        entity_type = request.args.get('entity_type', 'lead')
        data = db.table('custom_fields').select('*').eq('entity_type', entity_type).eq('active', True).order('sort_order').execute()
        return success_response({'fields': data.data})
    except Exception:
        return success_response({'fields': []})


@app.route('/api/custom-fields', methods=['POST'])
@check_role(['admin', 'manager'])
def create_custom_field():
    try:
        body = request.get_json()
        if not body or not body.get('field_name') or not body.get('field_label'):
            return error_response('field_name and field_label required')
        row = {
            'entity_type': body.get('entity_type', 'lead'),
            'field_name':  body['field_name'],
            'field_label': body['field_label'],
            'field_type':  body.get('field_type', 'text'),
            'options':     body.get('options', []),
            'required':    body.get('required', False),
        }
        data = db.table('custom_fields').insert(row).execute()
        return success_response({'field': data.data[0] if data.data else {}}, 'Field created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/custom-fields/<field_id>', methods=['DELETE'])
@check_role(['admin'])
def delete_custom_field(field_id):
    try:
        db.table('custom_fields').update({'active': False}).eq('id', field_id).execute()
        return success_response({}, 'Field deactivated')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/custom-fields/values/<entity_id>', methods=['GET'])
@check_role(['admin', 'manager'])
def get_custom_field_values(entity_id):
    """قيم الحقول المخصصة لكيان.

    كان `@require_auth` بس — أي موظف يقرا ويكتب قيم أي كيان بأي ID.
    الحقول المخصصة بتتظبط من لوحة الأدمن، ومفيش أي واجهة (لا الويب
    ولا الموبايل) بتنادي المسار ده، فالتقييد مالوش أثر على الاستخدام.
    """
    try:
        data = db.table('custom_field_values').select('*, custom_fields(*)').eq('entity_id', entity_id).execute()
        return success_response({'values': data.data})
    except Exception:
        return success_response({'values': []})


@app.route('/api/custom-fields/values/<entity_id>', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('custom_field_values_set')
def set_custom_field_values(entity_id):
    try:
        body = request.get_json()
        values = body.get('values', {})
        for field_id, value in values.items():
            db.table('custom_field_values').upsert({
                'field_id': field_id,
                'entity_id': entity_id,
                'value': str(value),
            }, on_conflict='field_id,entity_id').execute()
        return success_response({}, 'Values saved')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)



# ==================== DATABASE MANAGEMENT ====================

@app.route('/api/admin/database/stats', methods=['GET'])
@check_role(['admin'])
def database_stats():
    try:
        result = db.rpc('get_table_counts').execute()
        tables = [{'name': r['table_name'], 'count': r['row_count']} for r in (result.data or [])]
    except Exception:
        # Fallback: count main tables manually
        tables = []
        for tbl in ['leads', 'employees', 'listings', 'owners', 'transactions',
                     'offplan_projects', 'workflows', 'custom_fields', 'activity_feed',
                     'leaderboard', 'quests', 'admin_audit_log']:
            try:
                res = db.table(tbl).select('id', count='exact').limit(0).execute()
                tables.append({'name': tbl, 'count': res.count or 0})
            except Exception:
                logger.debug('عطل مكتوم في app.py:6438', exc_info=True)
    return success_response({'tables': tables})


@app.route('/api/admin/database/backup', methods=['POST'])
@check_role(['admin'])
@audit_log('database_backup', 'system')
def database_backup():
    """Export all main tables as CSV (triggers download)."""
    return success_response({'message': 'Use CSV export per-table for now', 'download_url': None})


@app.route('/api/admin/database/cleanup', methods=['POST'])
@check_role(['admin'])
@audit_log('database_cleanup', 'system')
def database_cleanup():
    """Clean old activity feed entries and expired data."""
    cutoff = (datetime.utcnow() - timedelta(days=90)).isoformat()
    with quiet():
        db.table('activity_feed').delete().lt('created_at', cutoff).execute()
    return success_response({'message': 'Cleanup complete — removed activity older than 90 days'})


# ==================== HOT LEADS (Random Events) ====================

@app.route('/api/hot-leads/spawn', methods=['POST'])
@check_role(['admin', 'manager'])
def spawn_hot_lead():
    """Manager spawns a golden Hot Lead on a random desk. First to claim wins +100 XP."""
    data = request.json or {}
    desk_index = data.get('desk_index')
    xp_reward = data.get('xp_reward', 100)
    duration_secs = data.get('duration_secs', 60)

    if desk_index is None:
        import random
        desk_index = random.randint(0, 5)

    expires_at = (datetime.utcnow() + timedelta(seconds=duration_secs)).isoformat()

    try:
        row = db.table('hot_lead_events').insert({
            'desk_index': desk_index,
            'xp_reward': xp_reward,
            'spawned_by': request.user_id,
            'expires_at': expires_at,
        }).execute()
        return success_response({'event': row.data, 'desk_index': desk_index, 'expires_at': expires_at})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/hot-leads/claim', methods=['POST'])
@require_auth
@rate_limit('hotlead_claim', max_per_min=30)
def claim_hot_lead():
    """Player claims the active Hot Lead. Race-condition safe via RPC."""
    data = request.json or {}
    event_id = data.get('event_id')
    if not event_id:
        return error_response('event_id required', 400)

    try:
        result = db.rpc('claim_hot_lead', {
            'p_user_id': request.user_id,
            'p_event_id': event_id,
        }).execute()

        claim = result.data or {}
        if claim.get('ok'):
            xp = claim.get('xp_reward', 100)
            with quiet():
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': request.user_id,
                    'p_xp': xp,
                    'p_coins': xp // 2,
                    'p_reason': 'hot_lead_claimed',
                }).execute()
            with quiet():
                db.table('actions_log').insert({
                    'employee_id': request.user_id,
                    'action': 'deal_closed',
                    'xp_earned': xp,
                    'coins_earned': xp // 2,
                    'details': {'type': 'hot_lead_claimed', 'event_id': event_id},
                }).execute()
        return success_response(claim)
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/hot-leads/active', methods=['GET'])
@require_auth
def get_active_hot_leads():
    """Get currently active (unclaimed, not expired) Hot Lead events."""
    try:
        now = datetime.utcnow().isoformat()
        res = db.table('hot_lead_events').select('*') \
            .is_('claimed_by', 'null') \
            .gte('expires_at', now) \
            .order('created_at', desc=True) \
            .limit(5).execute()
        return success_response({'events': res.data or []})
    except Exception:
        return success_response({'events': []})


# ==================== HIGH FIVES (Social) ====================

@app.route('/api/high-five/send', methods=['POST'])
@require_auth
@rate_limit('high_five', max_per_min=20)
def send_high_five():
    """Send a High Five to another player. Both get +5 XP. 5-min cooldown per pair."""
    data = request.json or {}
    to_user = data.get('to_user_id')
    if not to_user:
        return error_response('to_user_id required', 400)

    try:
        result = db.rpc('send_high_five', {
            'p_from': request.user_id,
            'p_to': to_user,
        }).execute()

        hf = result.data or {}
        if hf.get('ok'):
            # Award +5 XP to both players
            for uid in [request.user_id, to_user]:
                with quiet():
                    db.rpc('award_xp_and_coins', {
                        'p_employee_id': uid,
                        'p_xp': 5,
                        'p_coins': 2,
                        'p_reason': 'high_five',
                    }).execute()
        return success_response(hf)
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/high-fives/today', methods=['GET'])
@require_auth
def get_high_fives_today():
    """Get today's High Five history for the current user."""
    try:
        today = datetime.utcnow().strftime('%Y-%m-%d')
        given = db.table('high_fives').select('*, to_emp:employees!high_fives_to_user_fkey(full_name)') \
            .eq('from_user', request.user_id).gte('created_at', today).execute()
        received = db.table('high_fives').select('*, from_emp:employees!high_fives_from_user_fkey(full_name)') \
            .eq('to_user', request.user_id).gte('created_at', today).execute()
        return success_response({
            'given': given.data or [],
            'received': received.data or [],
            'total_given': len(given.data or []),
            'total_received': len(received.data or []),
        })
    except Exception:
        return success_response({'given': [], 'received': [], 'total_given': 0, 'total_received': 0})


# ==================== PARTNERSHIPS (شراكة بين موظفين) ====================
# شراكة peer-to-peer: موظف يدعو موظف تاني، التاني يقبل — من غير مدير.
# تقسيم عمولة متفق عليه + مشاركة ليدز (يدوي ليد-ليد أو سويتش "شارك الكل").

def _emp_role(uid):
    try:
        e = db.table('employees').select('role').eq('id', uid).single().execute()
        return (e.data or {}).get('role')
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:6608)', exc_info=True)
        return None


def _my_active_partnership(uid):
    """يرجّع شراكة الموظف النشطة أو المعلّقة (لو موجودة) — هو طرف فيها."""
    try:
        res = db.table('partnerships').select('*') \
            .or_(f'requester_id.eq.{pgrst_lit(uid)},'
                 f'partner_id.eq.{pgrst_lit(uid)}') \
            .in_('status', ['pending', 'active']).execute()
        return (res.data or [None])[0]
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:6619)', exc_info=True)
        return None


@app.route('/api/partnerships/colleagues', methods=['GET'])
@require_auth
def partnership_colleagues():
    """قائمة الزملاء المتاحين للدعوة (كل الموظفين النشطين ما عداي)."""
    try:
        res = db.table('employees').select('id, full_name, email, role') \
            .eq('is_active', True).execute()
        rows = [e for e in (res.data or []) if e['id'] != request.user_id]
        return success_response({'colleagues': rows})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/my', methods=['GET'])
@require_auth
def partnership_my():
    """شراكتي الحالية (نشطة/معلّقة) + بيانات الشريك + عدد الليدز المشتركة + الدعوات الواردة."""
    try:
        uid = request.user_id
        p = _my_active_partnership(uid)
        out = {'partnership': None, 'partner': None, 'incoming': [], 'shared_count': 0, 'i_am': None}
        # الدعوات الواردة (أنا الطرف المدعو والحالة pending)
        try:
            inc = db.table('partnerships').select('*').eq('partner_id', uid).eq('status', 'pending').execute()
            for row in (inc.data or []):
                r = db.table('employees').select('id, full_name, email').eq('id', row['requester_id']).single().execute()
                row['requester'] = r.data
                out['incoming'].append(row)
        except Exception:
            logger.debug('عطل مكتوم في app.py:6651', exc_info=True)
        if p:
            out['partnership'] = p
            out['i_am'] = 'requester' if p['requester_id'] == uid else 'partner'
            other_id = p['partner_id'] if p['requester_id'] == uid else p['requester_id']
            try:
                o = db.table('employees').select('id, full_name, email, role').eq('id', other_id).single().execute()
                out['partner'] = o.data
            except Exception:
                logger.debug('عطل مكتوم في app.py:6660', exc_info=True)
            try:
                c = db.table('shared_leads').select('id', count='exact').eq('partnership_id', p['id']).execute()
                out['shared_count'] = c.count or 0
            except Exception:
                logger.debug('عطل مكتوم في app.py:6665', exc_info=True)
        return success_response(out)
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/invite', methods=['POST'])
@require_auth
@rate_limit('partner_invite', max_per_min=10)
def partnership_invite():
    """دعوة موظف لشراكة. body: partner_id, requester_share, partner_share, share_all"""
    data = request.json or {}
    partner_id = data.get('partner_id')
    if not partner_id:
        return error_response('partner_id مطلوب', 400)
    if partner_id == request.user_id:
        return error_response('مينفعش تشارك نفسك 🙂', 400)
    try:
        req_share = float(data.get('requester_share', 50))
        par_share = float(data.get('partner_share', 50))
    except (TypeError, ValueError):
        return error_response('نسب التقسيم لازم أرقام', 400)
    if round(req_share + par_share) != 100:
        return error_response('مجموع نسب التقسيم لازم يكون 100%', 400)
    # منع لو عند أي طرف شراكة نشطة/معلّقة
    if _my_active_partnership(request.user_id):
        return error_response('عندك شراكة نشطة بالفعل — افسخها الأول', 400)
    if _my_active_partnership(partner_id):
        return error_response('الزميل ده عنده شراكة نشطة بالفعل', 400)
    try:
        row = db.table('partnerships').insert({
            'requester_id': request.user_id,
            'partner_id': partner_id,
            'status': 'pending',
            'requester_share': req_share,
            'partner_share': par_share,
            'share_all': bool(data.get('share_all', False)),
        }).execute()
        with quiet():
            _nm = (db.table('employees').select('full_name').eq('id', request.user_id).single().execute().data or {}).get('full_name') or 'زميلك'
            db.table('activity_feed').insert({'employee_id': partner_id, 'event_type': 'partnership_invite', 'title': f'🤝 دعوة شراكة من {_nm}', 'message': 'افتح «الفريق ← الشراكات» للرد على الدعوة', 'icon': '🤝', 'is_public': False, 'metadata': {'partnership_id': row.data[0]['id']}}).execute()
            send_push_to_employee(partner_id, '🤝 دعوة شراكة', f'{_nm} عايز يشاركك في الليدز')
        return success_response(row.data[0], 'تم إرسال دعوة الشراكة 🤝')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/<pid>/accept', methods=['POST'])
@require_auth
def partnership_accept(pid):
    """قبول دعوة شراكة (الطرف المدعو فقط)."""
    try:
        p = db.table('partnerships').select('*').eq('id', pid).single().execute()
        if not p.data:
            return error_response('الشراكة مش موجودة', 404)
        if p.data['partner_id'] != request.user_id:
            return error_response('الدعوة دي مش ليك', 403)
        if p.data['status'] != 'pending':
            return error_response('الدعوة مش معلّقة', 400)
        db.table('partnerships').update({
            'status': 'active', 'accepted_at': datetime.utcnow().isoformat(),
        }).eq('id', pid).execute()
        with quiet():
            _nm = (db.table('employees').select('full_name').eq('id', request.user_id).single().execute().data or {}).get('full_name') or 'شريكك'
            db.table('activity_feed').insert({'employee_id': p.data['requester_id'], 'event_type': 'partnership_accept', 'title': f'🎉 {_nm} قبل دعوة الشراكة', 'message': 'الشراكة بقت نشطة دلوقتي', 'icon': '🎉', 'is_public': False, 'metadata': {'partnership_id': pid}}).execute()
            send_push_to_employee(p.data['requester_id'], '🎉 الشراكة نشطة', f'{_nm} قبل دعوة الشراكة')
        return success_response({'id': pid}, 'الشراكة بقت نشطة 🎉')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/<pid>/reject', methods=['POST'])
@require_auth
def partnership_reject(pid):
    """رفض دعوة شراكة (الطرف المدعو فقط)."""
    try:
        p = db.table('partnerships').select('*').eq('id', pid).single().execute()
        if not p.data:
            return error_response('الشراكة مش موجودة', 404)
        if p.data['partner_id'] != request.user_id:
            return error_response('الدعوة دي مش ليك', 403)
        db.table('partnerships').update({'status': 'rejected'}).eq('id', pid).execute()
        with quiet():
            _nm = (db.table('employees').select('full_name').eq('id', request.user_id).single().execute().data or {}).get('full_name') or 'شريكك'
            db.table('activity_feed').insert({'employee_id': p.data['requester_id'], 'event_type': 'partnership_reject', 'title': f'😞 {_nm} رفض دعوة الشراكة', 'message': '', 'icon': '😞', 'is_public': False, 'metadata': {'partnership_id': pid}}).execute()
        return success_response({'id': pid}, 'تم رفض الدعوة')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/<pid>/end', methods=['POST'])
@require_auth
def partnership_end(pid):
    """فسخ الشراكة — أي طرف يقدر يخرج لوحده."""
    try:
        p = db.table('partnerships').select('*').eq('id', pid).single().execute()
        if not p.data:
            return error_response('الشراكة مش موجودة', 404)
        if request.user_id not in (p.data['requester_id'], p.data['partner_id']):
            return error_response('إنت مش طرف في الشراكة دي', 403)
        if p.data['status'] not in ('active', 'pending'):
            return error_response('الشراكة منتهية بالفعل', 400)
        db.table('partnerships').update({
            'status': 'ended', 'ended_at': datetime.utcnow().isoformat(), 'ended_by': request.user_id,
        }).eq('id', pid).execute()
        return success_response({'id': pid}, 'تم فسخ الشراكة')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/share-lead', methods=['POST'])
@require_auth
def partnership_share_lead():
    """مشاركة ليد مع الشريك (يدوي). body: lead_id — لازم الليد متوزّع عليّ وعندي شراكة نشطة."""
    data = request.json or {}
    lead_id = data.get('lead_id')
    if not lead_id:
        return error_response('lead_id مطلوب', 400)
    p = _my_active_partnership(request.user_id)
    if not p or p['status'] not in ('pending', 'active'):
        return error_response('مفيش شراكة', 400)
    try:
        lead = db.table('leads').select('id, assigned_to').eq('id', lead_id).single().execute()
        if not lead.data:
            return error_response('الليد مش موجود', 404)
        if lead.data['assigned_to'] != request.user_id:
            return error_response('الليد ده مش متوزّع عليك', 403)
        db.table('shared_leads').insert({
            'lead_id': lead_id, 'partnership_id': p['id'], 'shared_by': request.user_id,
        }).execute()
        return success_response({'lead_id': lead_id}, 'تمت مشاركة الليد مع شريكك ✅')
    except Exception as e:
        # تجاهل لو متشارك قبل كده (unique)
        if 'duplicate' in str(e).lower() or 'unique' in str(e).lower():
            return success_response({'lead_id': lead_id}, 'الليد متشارك بالفعل')
        return error_response(str(e), 500)


@app.route('/api/partnerships/unshare-lead', methods=['POST'])
@require_auth
def partnership_unshare_lead():
    """إلغاء مشاركة ليد. body: lead_id"""
    data = request.json or {}
    lead_id = data.get('lead_id')
    if not lead_id:
        return error_response('lead_id مطلوب', 400)
    p = _my_active_partnership(request.user_id)
    if not p:
        return error_response('مفيش شراكة', 400)
    try:
        db.table('shared_leads').delete().eq('partnership_id', p['id']).eq('lead_id', lead_id).execute()
        return success_response({'lead_id': lead_id}, 'تم إلغاء المشاركة')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/shared-leads', methods=['GET'])
@require_auth
def partnership_shared_leads():
    """الليدز المشتركة في شراكتي النشطة (سواء أنا اللي شاركتها أو شريكي)."""
    try:
        p = _my_active_partnership(request.user_id)
        if not p or p['status'] not in ('pending', 'active'):
            return success_response({'leads': [], 'share_all': False})
        # لو share_all مفعّل: اعرض كل ليدز الطرفين
        if p.get('share_all'):
            ids = [p['requester_id'], p['partner_id']]
            res = db.table('leads').select('*, projects(name, slug)') \
                .in_('assigned_to', ids).eq('is_active', True).execute()
            return success_response({'leads': res.data or [], 'share_all': True})
        # غير كده: الليدز المشتركة يدوي بس
        sh = db.table('shared_leads').select('lead_id, shared_by').eq('partnership_id', p['id']).execute()
        lead_ids = [r['lead_id'] for r in (sh.data or [])]
        if not lead_ids:
            return success_response({'leads': [], 'share_all': False})
        res = db.table('leads').select('*, projects(name, slug)').in_('id', lead_ids).execute()
        return success_response({'leads': res.data or [], 'share_all': False})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/all', methods=['GET'])
@check_role(['admin', 'manager'])
def partnership_all():
    """عرض كل الشراكات للرقابة (أدمن/مدير فقط — للعرض، مش للتدخل)."""
    try:
        res = db.table('partnerships').select('*').order('created_at', desc=True).execute()
        rows = res.data or []
        # ضمّ أسماء الطرفين
        emp = db.table('employees').select('id, full_name, email').execute()
        names = {e['id']: e for e in (emp.data or [])}
        for r in rows:
            r['requester'] = names.get(r['requester_id'])
            r['partner'] = names.get(r['partner_id'])
        return success_response({'partnerships': rows})
    except Exception as e:
        return error_response(str(e), 500)


# ==================== GAMIFICATION V3: SKILLS TREE ====================

@app.route('/api/skills', methods=['GET'])
@require_auth
def list_skills():
    """شجرة المهارات + المهارات اللي فتحتها + هل تقدر تفتح كل واحدة."""
    try:
        nodes = db.table('skill_nodes').select('*').eq(
            'is_active', True
        ).order('branch').order('tier').execute()
        mine = db.table('employee_skills').select('skill_key').eq(
            'employee_id', request.user_id
        ).execute()
        unlocked = {r['skill_key'] for r in (mine.data or [])}

        emp = db.table('employees').select('total_xp, syb_coins').eq(
            'id', request.user_id
        ).single().execute()
        xp = (emp.data or {}).get('total_xp', 0) or 0
        coins = (emp.data or {}).get('syb_coins', 0) or 0

        items = []
        for n in (nodes.data or []):
            is_unlocked = n['key'] in unlocked
            prereq_ok = (not n.get('requires_key')) or (n['requires_key'] in unlocked)
            items.append({
                **n,
                'unlocked': is_unlocked,
                'prereq_ok': prereq_ok,
                'can_unlock': (not is_unlocked) and prereq_ok
                and xp >= (n.get('xp_required') or 0)
                and coins >= (n.get('coin_cost') or 0),
            })
        return success_response({'skills': items, 'my_xp': xp, 'my_coins': coins,
                                 'unlocked': list(unlocked)})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/skills/unlock', methods=['POST'])
@require_auth
@rate_limit('skill_unlock', max_per_min=20)
def unlock_skill():
    """فتح مهارة (يصرف عملات عبر RPC ذرّي)."""
    data = request.json or {}
    skill_key = data.get('skill_key')
    if not skill_key:
        return error_response('skill_key مطلوب', 400)
    try:
        result = db.rpc('unlock_skill', {
            'p_employee_id': request.user_id,
            'p_skill_key': skill_key,
        }).execute()
        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)
        return success_response(result.data, 'فتحت مهارة جديدة! ✨')
    except Exception as e:
        return error_response(str(e), 500)


# ==================== GAMIFICATION V3: SEASONS ====================

@app.route('/api/seasons/active', methods=['GET'])
@require_auth
def active_season():
    """الموسم النشِط + ترتيبي + توب 10."""
    try:
        season = db.rpc('get_active_season', {}).execute()
        sdata = season.data or {'active': False}
        board = []
        my_score = None
        if sdata.get('active'):
            sid = sdata['id']
            top = db.table('season_participants').select(
                'employee_id, season_xp, season_coins, employees(name, level, avatar_color)'
            ).eq('season_id', sid).order('season_xp', desc=True).limit(10).execute()
            board = top.data or []
            mine = db.table('season_participants').select('season_xp, season_coins').eq(
                'season_id', sid
            ).eq('employee_id', request.user_id).execute()
            my_score = (mine.data or [None])[0]
        return success_response({'season': sdata, 'leaderboard': board, 'my_score': my_score})
    except Exception:
        return success_response({'season': {'active': False}, 'leaderboard': [], 'my_score': None})


@app.route('/api/seasons', methods=['GET'])
@require_auth
def list_seasons():
    """كل المواسم."""
    try:
        rows = db.table('seasons').select('*').order(
            'starts_at', desc=True
        ).execute()
        return success_response({'seasons': rows.data or []})
    except Exception:
        return success_response({'seasons': []})


@app.route('/api/admin/seasons', methods=['POST'])
@check_role(['admin'])
@audit_log('season_create', 'season')
def create_season():
    """إنشاء موسم جديد (Admin)."""
    data = request.json or {}
    name = (data.get('name') or '').strip()
    slug = (data.get('slug') or '').strip()
    ends_at = data.get('ends_at')
    if not name or not slug or not ends_at:
        return error_response('name و slug و ends_at مطلوبين', 400)
    try:
        row = db.table('seasons').insert({
            'name': name,
            'slug': slug,
            'theme': data.get('theme', 'default'),
            'starts_at': data.get('starts_at') or datetime.utcnow().isoformat(),
            'ends_at': ends_at,
            'is_active': data.get('is_active', True),
            'reward': data.get('reward') or {},
        }).execute()
        return success_response(row.data[0] if row.data else {}, 'تم إنشاء الموسم 🎉')
    except Exception as e:
        return error_response(str(e), 500)


# ==================== GAMIFICATION V3: ITEM TRADING ====================

@app.route('/api/trades', methods=['GET'])
@require_auth
def list_trades():
    """عروض المقايضة الواردة والصادرة."""
    try:
        incoming = db.table('trade_offers').select('*').eq(
            'to_employee', request.user_id
        ).order('created_at', desc=True).execute()
        outgoing = db.table('trade_offers').select('*').eq(
            'from_employee', request.user_id
        ).order('created_at', desc=True).execute()
        return success_response({
            'incoming': incoming.data or [],
            'outgoing': outgoing.data or [],
        })
    except Exception:
        return success_response({'incoming': [], 'outgoing': []})


@app.route('/api/trades/create', methods=['POST'])
@require_auth
@rate_limit('trade_create', max_per_min=20)
def create_trade_offer():
    """عرض عنصر مملوك للمقايضة على موظف تاني مقابل عملات."""
    data = request.json or {}
    to_employee = data.get('to_employee')
    purchase_id = data.get('purchase_id')
    request_coins = int(data.get('request_coins') or 0)
    if not to_employee or not purchase_id:
        return error_response('to_employee و purchase_id مطلوبين', 400)
    try:
        result = db.rpc('create_trade', {
            'p_from': request.user_id,
            'p_to': to_employee,
            'p_purchase_id': purchase_id,
            'p_request_coins': request_coins,
        }).execute()
        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)
        return success_response(result.data, 'تم إرسال عرض المقايضة 🔁')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/trades/<trade_id>/accept', methods=['POST'])
@require_auth
def accept_trade_offer(trade_id):
    """قبول عرض مقايضة (تحويل ذرّي للعملات والعنصر)."""
    try:
        result = db.rpc('accept_trade', {
            'p_trade_id': trade_id,
            'p_accepter': request.user_id,
        }).execute()
        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)
        return success_response(result.data, 'تمت المقايضة ✅')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/trades/<trade_id>/respond', methods=['POST'])
@require_auth
def respond_trade_offer(trade_id):
    """رفض (decline) أو إلغاء (cancel) عرض مقايضة."""
    data = request.json or {}
    action = data.get('action')
    if action not in ('decline', 'cancel'):
        return error_response("action لازم يكون 'decline' أو 'cancel'", 400)
    try:
        result = db.rpc('respond_trade', {
            'p_trade_id': trade_id,
            'p_actor': request.user_id,
            'p_action': action,
        }).execute()
        if result.data and result.data.get('error'):
            return error_response(result.data['error'], 400)
        return success_response(result.data, 'تم تحديث العرض')
    except Exception as e:
        return error_response(str(e), 500)


# ==================== ATTENDANCE (Check-in / Check-out) ====================

@app.route('/api/attendance/checkin', methods=['POST'])
@rate_limit('attendance', max_per_min=5)
def attendance_checkin():
    """تسجيل حضور الموظف — مرة واحدة في اليوم (مع GPS اختياري)"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')
        body = request.json or {}

        # ── GPS verification (privacy-first: نتحقق من داخل/خارج المكتب فقط، بدون تخزين الإحداثيات) ──
        lat = body.get('latitude')
        lng = body.get('longitude')
        accuracy = body.get('accuracy')          # دقة القراءة بالمتر (من المتصفح)
        gps_verified = False
        gps_distance_m = None
        gps_accuracy_m = None
        # location_status: in_office | outside_office | no_gps | gps_weak
        location_status = 'no_gps'

        try:
            gps_accuracy_m = round(float(accuracy), 1) if accuracy is not None else None
        except (TypeError, ValueError):
            gps_accuracy_m = None

        has_fix = lat is not None and lng is not None
        office_set = bool(OFFICE_LAT and OFFICE_LNG)

        if has_fix and office_set:
            # نرفض القراءة لو دقتها أسوأ من الحد المسموح (عشان ما نتهم حد غلط إنه برّه)
            if gps_accuracy_m is not None and gps_accuracy_m > GPS_MAX_ACCURACY_M:
                location_status = 'gps_weak'
            else:
                gps_distance_m = round(haversine_m(float(lat), float(lng), OFFICE_LAT, OFFICE_LNG), 1)
                # نسامح بهامش الدقة: المسافة الفعلية ممكن تقل بمقدار دقة القراءة
                effective_distance = gps_distance_m - (gps_accuracy_m or 0)
                gps_verified = effective_distance <= OFFICE_RADIUS_M
                location_status = 'in_office' if gps_verified else 'outside_office'

        # لو الـ GPS إجباري — لازم يكون جوه المكتب فعلاً
        if REQUIRE_GPS_CHECKIN:
            if location_status == 'outside_office':
                return error_response(
                    f'🚫 إنت مش في المكتب! المسافة {int(gps_distance_m)} متر والمسموح {OFFICE_RADIUS_M} متر — تعالى المكتب وسجّل من هناك', 403
                )
            if not has_fix:
                return error_response(
                    '📍 لازم تفعّل الموقع (GPS) عشان تسجّل حضور — التسجيل من المكتب بس', 403
                )
            if location_status == 'gps_weak':
                return error_response(
                    '📍 إشارة الموقع ضعيفة — اطلع لمكان مكشوف وحاول تاني', 403
                )
            if not office_set:
                return error_response(
                    '⚙️ إحداثيات المكتب مش متظبطة — كلّم الأدمن', 500
                )

        # تحقق إن ما سجلش حضور النهاردة
        existing = db.table('attendance').select('id') \
            .eq('employee_id', user_id).eq('date', today).execute()
        if existing.data:
            return error_response('أنت سجلت حضور النهاردة بالفعل', 409)

        # سجل الحضور (مع احتساب التأخير بتوقيت المكتب المحلي)
        _now_att = datetime.utcnow()
        _tz_off = _env_num('WORK_TZ_OFFSET', 4, float)
        _st_h = _env_num('WORK_START_HOUR', 9, int)
        _st_m = _env_num('WORK_START_MIN', 0, int)
        _grace = _env_num('WORK_LATE_GRACE_MIN', 30, int)
        _local_att = _now_att + timedelta(hours=_tz_off)
        _late_limit = _st_h * 60 + _st_m + _grace
        _att_status = 'late' if (_local_att.hour * 60 + _local_att.minute) > _late_limit else 'present'
        row = {
            'employee_id': user_id,
            'date': today,
            'check_in': _now_att.isoformat(),
            'status': _att_status,
        }
        # GPS fields — نخزّن النتيجة فقط (داخل/خارج + المسافة + الدقة)، مش الإحداثيات نفسها
        gps_fields = {
            'gps_verified': gps_verified,
            'location_status': location_status,
        }
        if gps_distance_m is not None:
            gps_fields['gps_distance_m'] = gps_distance_m
        if gps_accuracy_m is not None:
            gps_fields['gps_accuracy_m'] = gps_accuracy_m

        record = None
        # نحاول بكل الأعمدة، وننزل تدريجياً لو بعض الأعمدة مش موجودة في الـ schema
        for fields in (gps_fields,
                       {'gps_verified': gps_verified, 'gps_distance_m': gps_distance_m},
                       {}):
            try:
                record = db.table('attendance').insert({**row, **{k: v for k, v in fields.items() if v is not None}}).execute()
                break
            except Exception:
                record = None
                continue
        if record is None:
            record = db.table('attendance').insert(row).execute()

        # 🎮 أدي XP للحضور
        ph_mult = get_power_hour_multiplier()
        xp = int(20 * ph_mult)
        coins = int(5 * ph_mult)
        with quiet():
            db.rpc('award_xp_and_coins', {
                'p_employee_id': user_id,
                'p_xp': xp,
                'p_coins': coins,
                'p_reason': 'تسجيل حضور',
                'p_ref_type': 'action',
            }).execute()

        # سجل الأكشن
        with quiet():
            db.table('actions_log').insert({
                'employee_id': user_id,
                'action': 'check_in',
                'xp_earned': xp,
                'coins_earned': coins,
                'details': {'date': today}
            }).execute()

        with quiet():
            fire_webhooks('employee_checkin', {
                'employee_id': user_id, 'date': today,
                'gps_verified': gps_verified, 'location_status': location_status,
                'gps_distance_m': gps_distance_m,
            })

        # 🚨 إنذار «خارج المكتب» — يُطلق فقط لو الموظف سجّل وهو مش متأكد إنه بالمكتب.
        #     ملاحظة خصوصية: الإنذار بيحمل النتيجة (خارج/بدون GPS) + المسافة التقريبية فقط،
        #     ومش بيحمل إحداثيات الموظف الفعلية إطلاقاً.
        if location_status != 'in_office':
            emp_name = None
            with quiet():
                emp_row = db.table('employees').select('full_name').eq('id', user_id).limit(1).execute()
                if emp_row.data:
                    emp_name = emp_row.data[0].get('full_name')
            reason = {
                'outside_office': 'سجّل حضور وهو خارج نطاق المكتب',
                'no_gps': 'سجّل حضور بدون تفعيل تحديد الموقع',
                'gps_weak': 'سجّل حضور وإشارة الموقع ضعيفة/غير موثوقة',
            }.get(location_status, 'حضور بموقع غير مؤكَّد')
            with quiet():
                fire_webhooks('employee_outside_office', {
                    'employee_id': user_id,
                    'employee_name': emp_name,
                    'date': today,
                    'location_status': location_status,
                    'reason': reason,
                    # مسافة تقريبية فقط لو متاحة — بدون أي إحداثيات
                    'approx_distance_m': int(gps_distance_m) if gps_distance_m is not None else None,
                    'gps_accuracy_m': gps_accuracy_m,
                })

        return success_response({
            'attendance': record.data[0] if record.data else None,
            'xp_earned': xp,
            'coins_earned': coins,
            'gps_verified': gps_verified,
            'location_status': location_status,
            'gps_distance_m': gps_distance_m,
        }, 'تم تسجيل الحضور بنجاح ✅')
    except Exception as e:
        if 'attendance' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return error_response('جدول الحضور لسه ما اتعمل — شغّل schema_complete.sql في Supabase', 503)
        return error_response(f'خطأ في تسجيل الحضور: {str(e)}', 500)


@app.route('/api/backup/alert', methods=['POST'])
def backup_alert():
    """
    سكريبت النسخ الاحتياطي بيبلّغ هنا لما يفشل → إشعار للأونر.

    ⚠️ ليه ده موجود أصلاً: نسخة احتياطية بتفشل **في صمت** أخطر من
    مفيش نسخة خالص. مفيش نسخة = إنت عارف إنك مكشوف. نسخة بتفشل من
    ورا ضهرك = إنت فاكر نفسك متأمّن لحد اليوم اللي تحتاجها فيه.
    """
    secret = os.getenv('CRON_SECRET', '')
    if not secret or request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)

    msg = ((request.get_json(silent=True) or {}).get('message') or '').strip()
    if not msg:
        return error_response('message required', 400)
    logger.error('BACKUP FAILED: %s', msg)

    # ⚠️ **الإنذار ده لازم يطلع برّه النظام.**
    #
    # الإشعار جوّه التطبيق (تحت) بيوصل بس لو حد فتح البرنامج — ولو
    # التطبيق نفسه هو اللي واقع، مابيوصلش خالص. ونسخة احتياطية
    # بتفشل في صمت أخطر من مفيش نسخة: مفيش نسخة = إنت عارف إنك
    # مكشوف، ونسخة بتفشل من ورا ضهرك = إنت فاكر نفسك متأمّن لحد
    # اليوم اللي تحتاجها فيه.
    #
    # `ALERT_WEBHOOK` مش متظبط؟ الدالة بتسكت ومابتكسرش حاجة.
    with quiet('إنذار فشل النسخة الاحتياطية'):
        import alerting
        alerting.send('فشلت النسخة الاحتياطية', msg, key='backup_failed')

    try:
        owners = db.table('employees').select('id').in_(
            'role', ['admin', 'owner']).eq(
            'is_active', True).execute().data or []
        for o in owners:
            with quiet():
                send_push_to_employee(
                    o['id'], '🚨 النسخة الاحتياطية فشلت',
                    msg[:180], '/admin')
    except Exception as e:
        logger.warning('backup alert notify: %s', e)
    return success_response({'notified': True})


@app.route('/api/attendance/auto-checkout', methods=['POST'])
def attendance_auto_checkout():
    """خروج تلقائي لأي حد نسي يسجّل انصراف — بيتنده من الكرون بعد نهاية الدوام.
    محمي بـ CRON_SECRET (X-Cron-Secret)."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret:
        return error_response('CRON_SECRET غير مضبوط', 400)
    if request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)
    try:
        _tz_off = _env_num('WORK_TZ_OFFSET', 4, float)
        _end_h = _env_num('WORK_END_HOUR', 18, int)
        _end_m = _env_num('WORK_END_MIN', 0, int)

        now_utc = datetime.utcnow()
        local_now = now_utc + timedelta(hours=_tz_off)
        today = local_now.date().isoformat()

        # وقت نهاية الدوام بالـ UTC (عشان نحسب الساعات صح)
        end_local = local_now.replace(hour=_end_h, minute=_end_m, second=0, microsecond=0)
        end_utc = end_local - timedelta(hours=_tz_off)

        rows = db.table('attendance').select('id, employee_id, check_in') \
            .eq('date', today).is_('check_out', 'null').execute()

        closed = 0
        for rec in (rows.data or []):
            try:
                ci = rec.get('check_in')
                if not ci:
                    continue
                ci_dt = datetime.fromisoformat(str(ci).replace('Z', '+00:00')).replace(tzinfo=None)
                hours = round(max((end_utc - ci_dt).total_seconds() / 3600, 0), 2)
                db.table('attendance').update({
                    'check_out': end_utc.isoformat(),
                    'hours_worked': hours,
                    'notes': 'خروج تلقائي — الموظف مسجّلش انصراف',
                }).eq('id', rec['id']).execute()
                closed += 1
            except Exception:
                logger.debug('عطل مكتوم في app.py:7318', exc_info=True)
                continue

        return success_response({'closed': closed, 'date': today})
    except Exception as e:
        return error_response(f'خطأ في الخروج التلقائي: {str(e)}', 500)


@app.route('/api/attendance/checkout', methods=['POST'])
@rate_limit('attendance', max_per_min=5)
def attendance_checkout():
    """تسجيل انصراف الموظف"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')

        # لازم يكون سجل حضور الأول
        existing = db.table('attendance').select('*') \
            .eq('employee_id', user_id).eq('date', today).execute()
        if not existing.data:
            return error_response('لازم تسجل حضور الأول', 400)

        record = existing.data[0]
        if record.get('check_out'):
            return error_response('أنت سجلت انصراف النهاردة بالفعل', 409)

        # حساب ساعات العمل
        ci_str = record['check_in'].replace('Z', '').replace('+00:00', '')
        check_in_time = datetime.strptime(ci_str[:19], '%Y-%m-%dT%H:%M:%S')
        now = datetime.utcnow()
        hours_worked = round((now - check_in_time).total_seconds() / 3600, 2)

        # سجل الانصراف
        updated = db.table('attendance').update({
            'check_out': now.isoformat(),
            'hours_worked': hours_worked
        }).eq('id', record['id']).execute()

        # 🎮 XP إضافي لو اشتغل أكتر من 6 ساعات
        bonus_xp = 0
        bonus_coins = 0
        if hours_worked >= 6:
            ph_mult = get_power_hour_multiplier()
            bonus_xp = int(30 * ph_mult)
            bonus_coins = int(10 * ph_mult)
            with quiet():
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': user_id,
                    'p_xp': bonus_xp,
                    'p_coins': bonus_coins,
                    'p_reason': f'يوم عمل كامل ({hours_worked:.1f} ساعة)',
                    'p_ref_type': 'action',
                }).execute()

        with quiet():
            db.table('actions_log').insert({
                'employee_id': user_id,
                'action': 'check_out',
                'xp_earned': bonus_xp,
                'coins_earned': bonus_coins,
                'details': {'date': today, 'hours_worked': hours_worked}
            }).execute()

        return success_response({
            'attendance': updated.data[0] if updated.data else None,
            'hours_worked': hours_worked,
            'bonus_xp': bonus_xp,
            'bonus_coins': bonus_coins
        }, f'تم تسجيل الانصراف — اشتغلت {hours_worked:.1f} ساعة 👋')
    except Exception as e:
        if 'attendance' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return error_response('جدول الحضور لسه ما اتعمل — شغّل schema_complete.sql في Supabase', 503)
        return error_response(f'خطأ في تسجيل الانصراف: {str(e)}', 500)


@app.route('/api/attendance/status', methods=['GET'])
@rate_limit('attendance_status', max_per_min=30)
def attendance_status():
    """حالة حضور الموظف النهاردة"""
    try:
        user_id = request.user_id
        today = datetime.utcnow().strftime('%Y-%m-%d')

        record = db.table('attendance').select('*') \
            .eq('employee_id', user_id).eq('date', today).execute()

        if not record.data:
            return success_response({'status': 'not_checked_in', 'record': None})

        rec = record.data[0]
        if rec.get('check_out'):
            return success_response({'status': 'checked_out', 'record': rec})
        return success_response({'status': 'checked_in', 'record': rec})
    except Exception:
        return success_response({'status': 'not_checked_in', 'record': None})


@app.route('/api/attendance/history', methods=['GET'])
@rate_limit('attendance_history', max_per_min=15)
def attendance_history():
    """سجل حضور الموظف آخر 30 يوم"""
    try:
        user_id = request.user_id
        limit = min(int(request.args.get('limit', 30)), 90)

        records = db.table('attendance').select('*') \
            .eq('employee_id', user_id) \
            .order('date', desc=True) \
            .limit(limit).execute()

        return success_response({'history': records.data})
    except Exception:
        return success_response({'history': []})


@app.route('/api/admin/attendance', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_attendance():
    """سجل حضور كل الموظفين (للأدمن)"""
    try:
        date = request.args.get('date', datetime.utcnow().strftime('%Y-%m-%d'))

        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).eq('date', date).order('check_in', desc=True).execute()

        return success_response({'date': date, 'records': records.data})
    except Exception:
        return success_response({'date': request.args.get('date', ''), 'records': []})


@app.route('/api/admin/attendance/employee/<emp_id>', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_employee_attendance(emp_id):
    """سجل حضور موظف معيّن بالتواريخ (للأدمن)"""
    try:
        limit = min(int(request.args.get('limit', 60)), 180)
        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).eq('employee_id', emp_id).order('date', desc=True).limit(limit).execute()
        return success_response({'employee_id': emp_id, 'history': records.data})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/admin/attendance/office', methods=['GET', 'POST'])
@check_role(['admin'])
def attendance_office():
    """إعدادات الـ GPS للمكتب — GET يجيب الإحداثيات، POST يحفظها"""
    global OFFICE_LAT, OFFICE_LNG, OFFICE_RADIUS_M, REQUIRE_GPS_CHECKIN
    if request.method == 'GET':
        return success_response({
            'lat': OFFICE_LAT,
            'lng': OFFICE_LNG,
            'radius_m': OFFICE_RADIUS_M,
            'require_gps': REQUIRE_GPS_CHECKIN,
            'configured': bool(OFFICE_LAT and OFFICE_LNG),
        })
    # POST — إعادة إعداد (بيحدّث .env الـ runtime فقط — للحفظ الدائم عدّل .env يدوياً)
    data = request.json or {}
    if 'lat' in data:
        OFFICE_LAT = float(data['lat'])
        os.environ['OFFICE_LAT'] = str(OFFICE_LAT)
    if 'lng' in data:
        OFFICE_LNG = float(data['lng'])
        os.environ['OFFICE_LNG'] = str(OFFICE_LNG)
    if 'radius_m' in data:
        OFFICE_RADIUS_M = int(data['radius_m'])
        os.environ['OFFICE_RADIUS_METERS'] = str(OFFICE_RADIUS_M)
    if 'require_gps' in data:
        REQUIRE_GPS_CHECKIN = bool(data['require_gps'])
        os.environ['REQUIRE_GPS_CHECKIN'] = 'true' if REQUIRE_GPS_CHECKIN else 'false'
    return success_response({
        'lat': OFFICE_LAT, 'lng': OFFICE_LNG,
        'radius_m': OFFICE_RADIUS_M, 'require_gps': REQUIRE_GPS_CHECKIN,
    }, 'تم حفظ إعدادات GPS ✅')


@app.route('/api/admin/attendance/monthly', methods=['GET'])
@check_role(['admin', 'manager'])
def attendance_monthly():
    """تقرير الحضور الشهري لكل موظف"""
    try:
        year = int(request.args.get('year', datetime.utcnow().year))
        month = int(request.args.get('month', datetime.utcnow().month))
        from_date = f'{year}-{month:02d}-01'
        # آخر يوم في الشهر
        to_date = f'{year + 1}-01-01' if month == 12 else f'{year}-{month + 1:02d}-01'

        records = db.table('attendance').select(
            '*, employees(full_name, email, role, avatar_color)'
        ).gte('date', from_date).lt('date', to_date).execute()

        # تجميع per employee
        emp_map: dict = {}
        for r in (records.data or []):
            eid = r['employee_id']
            if eid not in emp_map:
                emp_map[eid] = {
                    'employee_id': eid,
                    'full_name': (r.get('employees') or {}).get('full_name', ''),
                    'email': (r.get('employees') or {}).get('email', ''),
                    'role': (r.get('employees') or {}).get('role', ''),
                    'avatar_color': (r.get('employees') or {}).get('avatar_color', '#00e5ff'),
                    'days_present': 0, 'days_late': 0, 'days_absent': 0,
                    'total_hours': 0.0, 'avg_checkin': [], 'avg_checkout': [],
                    'days_checked_out': 0,
                    'gps_verified_count': 0,
                }
            e = emp_map[eid]
            status = r.get('status', 'present')
            if status in ('present', 'remote'):
                e['days_present'] += 1
            elif status == 'late':
                e['days_late'] += 1
            elif status == 'absent':
                e['days_absent'] += 1
            e['total_hours'] = round(e['total_hours'] + float(r.get('hours_worked') or 0), 2)
            if r.get('gps_verified'):
                e['gps_verified_count'] += 1
            if r.get('check_in'):
                with quiet():
                    t = datetime.fromisoformat(r['check_in'].replace('Z', ''))
                    e['avg_checkin'].append(t.hour * 60 + t.minute)
            if r.get('check_out'):
                e['days_checked_out'] += 1
                with quiet():
                    to = datetime.fromisoformat(r['check_out'].replace('Z', ''))
                    e['avg_checkout'].append(to.hour * 60 + to.minute)

        # حساب متوسط وقت الحضور
        summary = []
        for e in emp_map.values():
            if e['avg_checkin']:
                avg_min = int(sum(e['avg_checkin']) / len(e['avg_checkin']))
                e['avg_checkin_time'] = f'{avg_min // 60:02d}:{avg_min % 60:02d}'
            else:
                e['avg_checkin_time'] = '—'
            del e['avg_checkin']
            if e['avg_checkout']:
                ao = int(sum(e['avg_checkout']) / len(e['avg_checkout']))
                e['avg_checkout_time'] = f'{ao // 60:02d}:{ao % 60:02d}'
            else:
                e['avg_checkout_time'] = '—'
            del e['avg_checkout']
            summary.append(e)

        summary.sort(key=lambda x: x['days_present'], reverse=True)
        return success_response({
            'year': year, 'month': month,
            'from_date': from_date, 'to_date': to_date,
            'summary': summary,
        })
    except Exception as e:
        return success_response({
            'year': int(request.args.get('year', datetime.utcnow().year)),
            'month': int(request.args.get('month', datetime.utcnow().month)),
            'from_date': '', 'to_date': '',
            'summary': [],
        })


@app.route('/api/internal/checkout-reminder', methods=['POST'])
def internal_checkout_reminder():
    """Auto checkout reminder for employees who checked in but not out today."""
    import fcm
    # ⚠️ كان `open('/root/gamified-crm/.internal_token')` — مسار
    # مطلق مكتوب في الكود، بيتقرا من القرص **في كل طلب** على مسار
    # مفتوح على النت. تلات مشاكل:
    #   • بيربط الكود بمكان نشر واحد (بيفشل في دوكر وفي التطوير)
    #   • قراية قرص لكل طلب غير موثّق = ناقل ضغط رخيص
    #   • المقارنة بـ`!=` مش ثابتة الزمن
    #
    # `INTERNAL_TOKEN` من البيئة هو الأصل، والملف باقي كاحتياطي
    # للنشر الحالي. المسار بقى قابل للضبط بدل ما يكون مثبّت.
    _secret = os.getenv('INTERNAL_TOKEN', '').strip()
    if not _secret:
        _token_file = os.getenv('INTERNAL_TOKEN_FILE',
                                '/root/gamified-crm/.internal_token')
        with quiet('قراءة ملف التوكن الداخلي', level='debug'), \
                open(_token_file) as _f:
            _secret = _f.read().strip()
    if not _secret:
        logger.error('INTERNAL_TOKEN مش متظبط — المسار %s مقفول',
                     request.path)
        return error_response('forbidden', 403)
    if not hmac.compare_digest(
            request.headers.get('X-Internal-Token', ''), _secret):
        return error_response('forbidden', 403)
    dry = request.args.get('dry') == '1'
    today = request.args.get('date') or datetime.utcnow().strftime('%Y-%m-%d')
    reminded = 0
    names = []
    try:
        rows = db.table('attendance').select('employee_id, check_in, check_out, employees(full_name)').eq('date', today).execute()
        for r in (rows.data or []):
            if not r.get('check_in') or r.get('check_out'):
                continue
            eid = r.get('employee_id')
            if not eid:
                continue
            names.append(((r.get('employees') or {}).get('full_name')) or eid)
            reminded += 1
            if dry:
                continue
            with quiet():
                db.table('activity_feed').insert({
                    'employee_id': eid,
                    'event_type': 'checkout_reminder',
                    'title': '⏰ متنساش تسجّل انصرافك',
                    'message': 'سجّلت حضور النهاردة ولسه ماسجّلتش انصراف، افتح التطبيق وسجّل انصرافك.',
                    'icon': '⏰',
                    'is_public': False,
                    'metadata': {'kind': 'checkout_reminder', 'date': today},
                }).execute()
            with quiet():
                _tks = db.table('device_tokens').select('token').eq('employee_id', eid).execute()
                _tl = [t['token'] for t in (_tks.data or []) if t.get('token')]
                if _tl:
                    fcm.send_fcm(_tl, '⏰ تذكير انصراف', 'متنساش تسجّل انصرافك النهاردة قبل ما تمشي.', {'type': 'checkout_reminder'})
        return success_response({'reminded': reminded, 'dry': dry, 'names': names, 'date': today})
    except Exception as e:
        return error_response('error: ' + str(e), 500)


# ==================== OUTBOUND WEBHOOKS ====================

@app.route('/api/webhooks', methods=['GET'])
@check_role(['admin'])
def list_webhooks():
    """قائمة الـ webhooks المسجلة"""
    try:
        rows = db.table('webhooks').select('id,url,events,is_active,created_at').order('created_at', desc=True).execute()
        return success_response({'webhooks': rows.data})
    except Exception:
        return success_response({'webhooks': []})


@app.route('/api/webhooks', methods=['POST'])
@check_role(['admin'])
@audit_log('webhook_create', target_type='webhook')
def create_webhook():
    """إضافة webhook جديد"""
    try:
        data = request.json or {}
        url = (data.get('url') or '').strip()
        events = data.get('events', ['*'])
        secret = data.get('secret', '')
        if not url or not url.startswith('http'):
            return error_response('URL غير صالح', 400)
        row = db.table('webhooks').insert({
            'url': url,
            'events': events,
            'secret': secret,
            'is_active': True,
        }).execute()
        return success_response(row.data[0] if row.data else {}, 'تم إضافة الـ webhook ✅', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/webhooks/<wh_id>', methods=['PATCH'])
@check_role(['admin'])
def update_webhook(wh_id):
    """تعديل webhook"""
    try:
        data = request.json or {}
        allowed = {k: v for k, v in data.items() if k in ('url', 'events', 'secret', 'is_active')}
        row = db.table('webhooks').update(allowed).eq('id', wh_id).execute()
        return success_response(row.data[0] if row.data else {})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/webhooks/<wh_id>', methods=['DELETE'])
@check_role(['admin'])
@audit_log('webhook_delete', target_type='webhook')
def delete_webhook(wh_id):
    """حذف webhook"""
    try:
        db.table('webhooks').delete().eq('id', wh_id).execute()
        return success_response(None, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/webhooks/test/<wh_id>', methods=['POST'])
@check_role(['admin'])
def test_webhook(wh_id):
    """إرسال ping تجريبي للـ webhook"""
    try:
        row = db.table('webhooks').select('*').eq('id', wh_id).single().execute()
        if not row.data:
            return error_response('Webhook غير موجود', 404)
        fire_webhooks('ping', {'message': 'AlSaeb webhook test', 'webhook_id': wh_id})
        return success_response(None, 'تم إرسال الـ ping ✅')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== AI WEEKLY REPORT ====================

@app.route('/api/admin/reports/weekly', methods=['GET'])
@check_role(['admin', 'manager'])
def weekly_ai_report():
    """تقرير AI أسبوعي لأداء الفريق"""
    try:
        # الفترة من الواجهة: ١ (يومي) لحد ٣٦٥. الحدود عشان `days=0`
        # يخلّي التقرير فاضي، و`days=99999` يقرا الجدول كله.
        try:
            days = int(request.args.get('days', 7))
        except (TypeError, ValueError):
            days = 7
        days = max(1, min(days, 365))
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()

        # جمع إحصائيات الفترة
        actions = db.table('actions_log').select(
            'action,xp_earned,coins_earned,employee_id'
        ).gte('created_at', since).execute()

        employees = db.table('employees').select(
            'id,full_name,total_xp,total_deals,level'
        ).eq('is_active', True).execute()

        # تجميع الإحصائيات
        totals: dict = {}
        action_counts: dict = {}
        for a in (actions.data or []):
            eid = a['employee_id']
            totals[eid] = totals.get(eid, 0) + (a.get('xp_earned') or 0)
            act = a.get('action', 'other')
            action_counts[act] = action_counts.get(act, 0) + 1

        top_performers = sorted(
            [{'id': k, 'xp': v} for k, v in totals.items()],
            key=lambda x: x['xp'], reverse=True
        )[:5]

        emp_map = {e['id']: e['full_name'] for e in (employees.data or [])}
        for p in top_performers:
            p['name'] = emp_map.get(p['id'], 'unknown')

        stats_summary = {
            'period_days': days,
            'total_actions': len(actions.data or []),
            'action_breakdown': action_counts,
            'top_performers': top_performers,
            'total_xp_awarded': sum(totals.values()),
        }

        # استدعاء AI لتلخيص الأداء
        prompt = (
            f"أنت مدير مبيعات خبير. هنا إحصائيات فريق المبيعات خلال {days} أيام الأخيرة:\n"
            f"{json.dumps(stats_summary, ensure_ascii=False, indent=2)}\n\n"
            "اكتب تقرير موجز (150-200 كلمة) بالعربي يشمل:\n"
            "1. أبرز الإنجازات\n"
            "2. نقاط القوة في الفريق\n"
            "3. توصيات للأسبوع القادم\n"
            "اكتب بأسلوب إيجابي ومحفز."
        )

        ai_report = ai_client.generate_text(prompt) if hasattr(ai_client, 'generate_text') else (
            f"أداء الفريق خلال {days} أيام: {stats_summary['total_actions']} إجراء، "
            f"أعلى XP: {top_performers[0]['name'] if top_performers else '—'} "
            f"بـ {top_performers[0]['xp'] if top_performers else 0} نقطة."
        )

        return success_response({
            'stats': stats_summary,
            'ai_report': ai_report,
            'generated_at': datetime.utcnow().isoformat(),
        })
    except Exception as e:
        # الـexcept كان صامت تماماً — التقرير بيطلع فاضي والسبب مجهول.
        # ده مقبول للواجهة (أحسن من شاشة خطأ) بس **لازم يتسجّل**،
        # وبيرجّع الفترة المطلوبة مش 7 ثابتة عشان الرقم مايكدبش.
        logger.exception('weekly report failed: %s', e)
        return success_response({
            'stats': {'period_days': locals().get('days', 7), 'total_actions': 0,
                      'action_breakdown': {}, 'top_performers': [], 'total_xp_awarded': 0},
            'ai_report': '',
            'error': 'تعذّر توليد التقرير — شوف اللوج',
            'generated_at': datetime.utcnow().isoformat(),
        })


# ==================== AD CAMPAIGNS (الإعلانات) ====================

# ── إدارة إعلانات ميتا الحيّة (المرحلة A: تفعيل/تعطيل) ──
@app.route('/api/admin/ads/live', methods=['GET'])
@require_marketing
def ads_live_campaigns():
    """الحملات الحيّة من ميتا بحالتها (ACTIVE/PAUSED) — للتحكم."""
    import meta_ads
    return success_response(meta_ads.list_campaigns())


@app.route('/api/admin/ads/<campaign_id>/status', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_status', target_type='campaign')
def ads_set_status(campaign_id):
    """
    تفعيل/تعطيل حملة على ميتا. body: {active: true|false}.

    ⚠️ الفلوس حقيقية — active=صرف فوري. محمي admin + مسجّل في التدقيق.
    """
    body = request.get_json() or {}
    active = bool(body.get('active'))
    import meta_ads
    r = meta_ads.set_campaign_status(campaign_id, active)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل تغيير الحالة', 502)
    return success_response(r, 'تم تفعيل الحملة' if active else 'تم تعطيل الحملة')


@app.route('/api/admin/ads/live-summary', methods=['GET'])
@require_marketing
def ads_live_summary():
    """إجماليات حساب فيسبوك (آخر ٣٠ يوم) — للشريط المجمّع فوق صفحة الإعلانات."""
    import meta_ads
    # ⚠️ نسخة مالهاش حساب إعلانات مربوط (عميل جديد، ديمو) كانت بترجع
    # 502 كل مرة الشاشة تتفتح — خطأ أحمر في الكونسول على حاجة مش عطل.
    if not meta_ads.is_configured():
        return success_response({'configured': False, 'summary': {}})
    r = meta_ads.account_summary(days=30)
    if not r.get('ok'):
        return error_response(r.get('error') or 'تعذّر جلب الإجماليات', 502)
    return success_response(r)


@app.route('/api/admin/ads/live/<campaign_id>', methods=['GET'])
@require_marketing
def ads_get_live_details(campaign_id):
    """تفاصيل حملة فيسبوك واحدة + إحصائياتها + مجموعاتها — لصفحة التفاصيل."""
    import meta_ads
    r = meta_ads.get_campaign_details(campaign_id)
    if not r.get('ok'):
        return error_response(r.get('error') or 'تعذّر جلب التفاصيل', 502)
    return success_response(r)


@app.route('/api/admin/ads/live/<campaign_id>', methods=['DELETE'])
@require_marketing
@audit_log('ad_campaign_delete_live', target_type='campaign')
def ads_delete_live(campaign_id):
    """يمسح حملة نهائيًا من ميتا. محمي admin + مسجّل. لا رجعة فيه."""
    import meta_ads
    r = meta_ads.delete_campaign(campaign_id)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل حذف الحملة', 502)
    return success_response(r, 'تم حذف الحملة من فيسبوك')


@app.route('/api/admin/ads/live/<campaign_id>/duplicate', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_duplicate_live', target_type='campaign')
def ads_duplicate_live(campaign_id):
    """
    ينشئ حملة جديدة بنسخ حملة مُجرّبة — كلها PAUSED (مفيش صرف).
    body: {name?: اسم النسخة}. ده أضمن طريق لإنشاء إعلان من السيستم.
    """
    body = request.get_json() or {}
    new_name = (body.get('name') or '').strip() or None
    import meta_ads
    r = meta_ads.duplicate_campaign(campaign_id, new_name)
    if not r.get('ok'):
        return error_response(r.get('error') or 'فشل إنشاء النسخة', 502)
    return success_response(r, 'اتعملت نسخة موقوفة — راجعها وشغّلها لما تجهز')


@app.route('/api/admin/ads/pull-leads', methods=['POST'])
@require_marketing
@audit_log('ad_pull_leads', target_type='campaign')
def ads_pull_leads():
    """
    يسحب ليدز إعلانات فيسبوك مباشرة (بديل/باك-أب للويبهوك) ويضيفها
    للـCRM موزّعة على العدلي. body: {days?: 30}. بيرجّع أعداد.
    """
    body = request.get_json(silent=True) or {}
    days = int(body.get('days') or 30)
    import fb_lead_sync
    res = fb_lead_sync.sync(days=days)
    if not res.get('ok'):
        return error_response(res.get('error') or 'فشل سحب الليدز', 502)
    return success_response(
        res, f"اتسحب {res['created']} ليد جديد ({res['updated']} موجود قبل كده)")


@app.route('/api/admin/ads', methods=['GET'])
@require_marketing
def list_ad_campaigns():
    """كل الإعلانات مع إحصائيات الليدز"""
    try:
        platform = request.args.get('platform')
        status = request.args.get('status')
        project_id = request.args.get('project_id')
        search = request.args.get('search', '').strip()
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))

        q = db.table('ad_campaigns').select(
            '*, projects(name, slug)'
        ).order('created_at', desc=True)

        if platform:
            q = q.eq('platform', platform)
        if status:
            q = q.eq('status', status)
        if project_id:
            q = q.eq('project_id', project_id)
        if search:
            q = q.or_(or_ilike(
                ('name', 'platform_campaign_id', 'notes'), search))

        q = q.range((page - 1) * per_page, page * per_page - 1)
        result = q.execute()
        campaigns = result.data or []

        # إحصائيات الليدز لكل إعلان
        for camp in campaigns:
            leads_q = db.table('leads').select(
                'id', count='exact'
            ).eq('ad_campaign_id', camp['id']).eq('is_active', True).execute()
            camp['leads_count'] = leads_q.count or 0

            won_q = db.table('leads').select(
                'id', count='exact'
            ).eq('ad_campaign_id', camp['id']).eq('status', 'closed_won').execute()
            camp['won_count'] = won_q.count or 0

            spent = float(camp.get('spent') or 0)
            camp['cpl'] = round(spent / camp['leads_count'], 2) if camp['leads_count'] > 0 else 0

        return success_response({
            'campaigns': campaigns,
            'page': page,
            'per_page': per_page,
        })
    except Exception as e:
        if 'ad_campaigns' in str(e) and ('not find' in str(e) or 'does not exist' in str(e)):
            return success_response({'campaigns': [], 'page': 1, 'per_page': 20},
                                    'جدول الإعلانات لسه ما اتعمل — شغّل schema_complete.sql في Supabase')
        return error_response(f"Ads List Error: {str(e)}", 500)


@app.route('/api/admin/ads', methods=['POST'])
@require_marketing
@audit_log('ad_campaign_create')
def create_ad_campaign():
    """إنشاء إعلان جديد"""
    try:
        body = request.get_json()
        if not body.get('name') or not body.get('platform'):
            return error_response('الاسم والمنصة مطلوبين', 400)

        def safe_int(v, mx=2_000_000_000):
            try:
                return min(int(v), mx)
            except (TypeError, ValueError):
                logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:7861)', exc_info=True)
                return 0

        row = {
            'name': body['name'],
            'platform': body['platform'],
            'project_id': body.get('project_id') or None,
            'platform_campaign_id': body.get('platform_campaign_id') or None,
            'status': body.get('status', 'active'),
            'budget': float(body.get('budget') or 0),
            'spent': float(body.get('spent') or 0),
            'currency': body.get('currency', 'AED'),
            'start_date': body.get('start_date') or None,
            'end_date': body.get('end_date') or None,
            'target_audience': body.get('target_audience') or None,
            'ad_content': body.get('ad_content', {}),
            'impressions': safe_int(body.get('impressions', 0)),
            'clicks': safe_int(body.get('clicks', 0)),
            'utm_source': body.get('utm_source') or None,
            'utm_medium': body.get('utm_medium') or None,
            'utm_campaign': body.get('utm_campaign') or None,
            'notes': body.get('notes') or None,
            'created_by': request.user_id,
        }
        result = db.table('ad_campaigns').insert(row).execute()
        return success_response(result.data[0] if result.data else {}, 'تم إنشاء الإعلان ✅', 201)
    except Exception as e:
        return error_response(f"Ad Create Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>', methods=['GET'])
@require_marketing
def get_ad_campaign(ad_id):
    """تفاصيل إعلان واحد مع الليدز المرتبطة"""
    try:
        camp = db.table('ad_campaigns').select(
            '*, projects(name, slug)'
        ).eq('id', ad_id).single().execute()

        leads = db.table('leads').select(
            'id, name, phone, email, status, lead_score, created_at'
        ).eq('ad_campaign_id', ad_id).order('created_at', desc=True).limit(50).execute()

        return success_response({
            'campaign': camp.data,
            'leads': leads.data or [],
        })
    except Exception as e:
        return error_response(f"Ad Detail Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>', methods=['PATCH'])
@require_marketing
@audit_log('ad_campaign_update')
def update_ad_campaign(ad_id):
    """تعديل بيانات إعلان"""
    try:
        body = request.get_json()
        allowed = [
            'name', 'platform', 'project_id', 'platform_campaign_id',
            'status', 'budget', 'spent', 'currency', 'start_date', 'end_date',
            'target_audience', 'ad_content', 'impressions', 'clicks',
            'utm_source', 'utm_medium', 'utm_campaign', 'notes',
        ]
        updates = {k: body[k] for k in allowed if k in body}
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم التعديل ✅')
    except Exception as e:
        return error_response(f"Ad Update Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>', methods=['DELETE'])
@require_marketing
@audit_log('ad_campaign_delete')
def delete_ad_campaign(ad_id):
    """حذف إعلان (soft: فك ارتباط الليدز أولاً)"""
    try:
        # فك ارتباط الليدز قبل الحذف
        db.table('leads').update(
            {'ad_campaign_id': None}
        ).eq('ad_campaign_id', ad_id).execute()

        db.table('ad_campaigns').delete().eq('id', ad_id).execute()
        return success_response(None, 'تم حذف الإعلان')
    except Exception as e:
        return error_response(f"Ad Delete Error: {str(e)}", 500)


@app.route('/api/admin/ads/delete-multiple', methods=['POST'])
@require_marketing
@audit_log('ad_campaigns_bulk_delete')
def delete_multiple_ad_campaigns():
    """حذف جماعي للإعلانات."""
    try:
        body = request.get_json() or {}
        ad_ids = body.get('ids', [])
        if not ad_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # فك ارتباط الليدز قبل الحذف
        with quiet():
            db.table('leads').update(
                {'ad_campaign_id': None}
            ).in_('ad_campaign_id', ad_ids).execute()

        db.table('ad_campaigns').delete().in_('id', ad_ids).execute()
        return success_response(None, f'تم حذف {len(ad_ids)} من الإعلانات بنجاح')
    except Exception as e:
        return error_response(f"Ads Bulk Delete Error: {str(e)}", 500)


@app.route('/api/admin/ads/dashboard', methods=['GET'])
@require_marketing
def ads_dashboard():
    """إحصائيات شاملة لكل الإعلانات"""
    try:
        camps = db.table('ad_campaigns').select('*').execute()
        all_camps = camps.data or []

        total_budget = sum(float(c.get('budget') or 0) for c in all_camps)
        total_spent = sum(float(c.get('spent') or 0) for c in all_camps)
        total_impressions = sum(int(c.get('impressions') or 0) for c in all_camps)
        total_clicks = sum(int(c.get('clicks') or 0) for c in all_camps)

        # ليدز من إعلانات
        ad_leads = db.table('leads').select(
            'id', count='exact'
        ).not_.is_('ad_campaign_id', 'null').eq('is_active', True).execute()
        total_ad_leads = ad_leads.count or 0

        won_leads = db.table('leads').select(
            'id', count='exact'
        ).not_.is_('ad_campaign_id', 'null').eq('status', 'closed_won').execute()
        total_won = won_leads.count or 0

        cpl = round(total_spent / total_ad_leads, 2) if total_ad_leads > 0 else 0
        ctr = round((total_clicks / total_impressions) * 100, 2) if total_impressions > 0 else 0
        conversion_rate = round((total_won / total_ad_leads) * 100, 2) if total_ad_leads > 0 else 0

        # حسب المنصة
        by_platform = {}
        for c in all_camps:
            p = c.get('platform', 'other')
            if p not in by_platform:
                by_platform[p] = {'count': 0, 'spent': 0, 'budget': 0, 'impressions': 0, 'clicks': 0}
            by_platform[p]['count'] += 1
            by_platform[p]['spent'] += float(c.get('spent') or 0)
            by_platform[p]['budget'] += float(c.get('budget') or 0)
            by_platform[p]['impressions'] += int(c.get('impressions') or 0)
            by_platform[p]['clicks'] += int(c.get('clicks') or 0)

        # حسب الحالة
        by_status = {}
        for c in all_camps:
            s = c.get('status', 'active')
            by_status[s] = by_status.get(s, 0) + 1

        return success_response({
            'total_campaigns': len(all_camps),
            'total_budget': total_budget,
            'total_spent': total_spent,
            'total_impressions': total_impressions,
            'total_clicks': total_clicks,
            'total_leads': total_ad_leads,
            'total_won': total_won,
            'cpl': cpl,
            'ctr': ctr,
            'conversion_rate': conversion_rate,
            'by_platform': by_platform,
            'by_status': by_status,
        })
    except Exception as e:
        return error_response(f"Ads Dashboard Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>/update-stats', methods=['POST'])
@require_marketing
def update_ad_stats(ad_id):
    """تحديث إحصائيات الإعلان يدوياً (impressions, clicks, spent)"""
    try:
        body = request.get_json()
        updates = {}
        if 'impressions' in body:
            updates['impressions'] = int(body['impressions'])
        if 'clicks' in body:
            updates['clicks'] = int(body['clicks'])
        if 'spent' in body:
            updates['spent'] = float(body['spent'])
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        return success_response(result.data[0] if result.data else {}, 'تم تحديث الإحصائيات ✅')
    except Exception as e:
        return error_response(f"Stats Update Error: {str(e)}", 500)


# ==================== AD WEBHOOK — LEAD INGESTION ====================
# Facebook Lead Ads webhook + Generic webhook for any platform
# الليدز بتنزل تلقائي من الإعلانات وتتربط بالحملة

FB_VERIFY_TOKEN = os.getenv('FB_VERIFY_TOKEN', 'alsaeb_crm_verify')
FB_APP_SECRET = os.getenv('FB_APP_SECRET', '')


def _auto_assign_lead(lead_id):
    """
    Round-robin assign a webhook lead to the next available agent.

    ⚠️ الدور هنا كان مكتوب 'agent' والقيمة الصح في user_role هي
    'sales_agent'. الاستعلام كان بيرجّع فاضي **دايماً**، فمفيش ليد
    جاي من ويبهوك أو واتساب كان بيتعيّن لحد — و`except: pass` كان
    بيبلع السكات. دي كانت السبب الأساسي لتكوّم الليدز بلا أصحاب.
    """
    try:
        # بناخد كذا مرشّح مش واحد، عشان لو الأول موقوف (تحت الحد
        # اليومي) نعدّي للي بعده. لو أخدنا واحد بس وطلع موقوف، الليد
        # كان هيفضل في البول من غير سبب.
        agents = db.table('employees').select('id').eq(
            'role', 'sales_agent'
        ).eq('is_active', True).order(
            'last_lead_assigned_at', desc=False).limit(10).execute()

        if agents.data:
            import sales_targets
            available = [a for a in agents.data
                         if not sales_targets.is_on_hold(db, a['id'])]
            # لو الكل موقوف، بنوزّع عادي بدل ما الليد يضيع. الوقف
            # هدفه يضغط على الواقف، مش يوقف شغل الشركة.
            if available:
                agents.data = available
            else:
                logger.warning('auto-assign: كل المندوبين موقوفين — '
                               'وزّعنا عادي عشان الليد %s مايضيعش', lead_id)
        if not agents.data:
            # مفيش مندوبين نشطين — الليد بيفضل في البول. بنسجّلها
            # عشان الحالة دي ماتفضلش صامتة تاني.
            logger.warning('auto-assign: مفيش مندوب نشط — الليد %s سابته في البول', lead_id)
            return
        if agents.data:
            agent_id = agents.data[0]['id']
            db.table('leads').update({
                'assigned_to': agent_id,
                'status': 'new',
            }).eq('id', lead_id).execute()
            db.table('employees').update({
                'last_lead_assigned_at': datetime.utcnow().isoformat(),
            }).eq('id', agent_id).execute()
    except Exception as e:
        # مابيوقفش إنشاء الليد — بس بيتسجّل. الصمت التام هنا خلّى
        # باج الدور يعدّي شهور من غير ما حد يلاحظ.
        logger.warning('auto-assign فشل لليد %s: %s', lead_id, e)


# ═══════════════════════════════════════════════════════════════
#  أداء إعلانات ميتا
# ═══════════════════════════════════════════════════════════════

def _mark_leadgen(leadgen_id, status, **extra):
    """
    يحدّث حالة حدث ليد جاي من ميتا.

    ⚠️ الدالة دي كانت متعرّفة **جوّه الحلقة** وبتلتقط `leadgen_id`
    من المدى الخارجي. كانت شغّالة بالصدفة لأنها بتتنده في نفس
    الدورة — بس أي تأجيل (نقل لـthread، أو تجميع النداءات) كان
    هيخلّي كل الأحداث تتعلّم بآخر id في الدفعة.
    """
    with quiet('تحديث حالة حدث ميتا'):
        db.table('meta_leadgen_events').update({
            'status': status,
            'processed_at': datetime.utcnow().isoformat(),
            **extra,
        }).eq('leadgen_id', str(leadgen_id)).execute()


@app.route('/api/meta/status', methods=['GET'])
@require_marketing
def meta_status():
    """
    الربط شغّال ولا لأ — **بالحقيقة مش بوجود المفاتيح**.

    ⚠️ «المفتاح موجود» مش معناه «الربط شغّال»: التوكن بيخلص،
    والصلاحيات بتتسحب، والحساب بيتغيّر. الفحص ده بينده ميتا
    فعلاً ويرجّع رسالتها بنصّها.
    """
    import meta_ads
    if not meta_ads.is_configured():
        # ⚠️ نفرّق بين «ناقص» و«قيمة قالب اتنسيت». التانية بتخدع
        # أي فحص بيسأل «موجود؟» — والفرق ده ضيّع وقت فعلاً.
        raw = os.getenv('META_ADS_TOKEN') or os.getenv('WHATSAPP_TOKEN') or ''
        if raw and not meta_ads.looks_real(raw):
            why = (f'التوكن قيمة وهمية من القالب (طوله {len(raw)} حرف) — '
                   'مش مفتاح حقيقي')
        else:
            why = 'META_ADS_TOKEN أو META_AD_ACCOUNT_ID مش متظبطين في .env'
        return success_response({'configured': False, 'ok': False, 'error': why})
    res = meta_ads.fetch_insights(days=7)
    return success_response({
        'configured': True, 'ok': res['ok'], 'error': res['error'],
        'campaigns_seen': len(res['campaigns']),
    })


@app.route('/api/meta/sync', methods=['POST'])
@require_marketing
@audit_log('meta_ads_sync')
def meta_sync():
    """يسحب الصرف والظهور من ميتا ويحدّث الحملات المربوطة."""
    import meta_ads
    res = meta_ads.sync_to_db(db, days=30)
    if not res['ok']:
        return error_response(f"سحب أرقام ميتا فشل: {res['error']}", 502)
    msg = f"اتحدّثت {res['updated']} حملة"
    if res['unmatched']:
        msg += f" · و{len(res['unmatched'])} حملة على ميتا مش مربوطة عندك"
    return success_response(res, msg)


@app.route('/api/meta/cost-per-lead', methods=['GET'])
@require_marketing
def meta_cost_per_lead():
    """
    الصرف مقابل الليدز **اللي وصلت النظام فعلاً**.

    مش رقم ليدز ميتا — ميتا بتعدّ الفورم، والنظام بيعدّ اللي
    وصل لمندوب. التاني هو اللي بتشتري بيه.
    """
    import meta_ads
    res = meta_ads.cost_per_lead(db, days=30)
    if not res['ok']:
        return error_response(res['error'], 500)
    return success_response(res)


@app.route('/api/meta/leadgen-log', methods=['GET'])
@require_marketing
def meta_leadgen_log():
    """
    آخر أحداث ليدز ميتا وحالتها.

    ⚠️ ده المكان اللي بيقول لك **ليه ليد مجاش**. من غيره،
    «الإعلان شغّال ومفيش ليدز» سؤال مالوش إجابة.
    """
    try:
        rows = db.table('meta_leadgen_events').select(
            'leadgen_id, page_id, form_id, status, error, created_at, lead_id'
        ).order('created_at', desc=True).limit(100).execute().data or []
    except Exception as e:
        return error_response(f'تعذّر قراءة السجل: {e}', 500)
    counts = {}
    for r in rows:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    return success_response({'events': rows, 'counts': counts})


@app.route('/webhook/facebook', methods=['GET'])
def facebook_webhook_verify():
    """Facebook webhook verification (hub.mode=subscribe)."""
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    if mode == 'subscribe' and token == FB_VERIFY_TOKEN:
        return Response(challenge, status=200, mimetype='text/plain')
    return Response('Forbidden', status=403)


@app.route('/webhook/facebook', methods=['POST'])
def facebook_webhook_receive():
    """استقبال ليدز من Facebook Lead Ads (leadgen events)."""
    # التحقق من التوقيع — **إجباري**
    #
    # ⚠️ كان `if FB_APP_SECRET:` والتعليق مكتوب فيه «اختياري».
    # السر الناقص كان بيلغي التحقق بدل ما يقفل المسار، والمسار ده
    # بينشئ **ليدز** في الـCRM. من غير توقيع أي حد يحقن ليدز مزيفة
    # ويلوّث التوزيع والإحصائيات ونسب تحويل الحملات.
    #
    # ⚠️ التحقق طلع بره الـ`try` كمان: كان جوّاه، فأي استثناء وقته
    # كان بيروح للـ`except` تحت اللي بيرجّع رد **نجاح** لميتا.
    # يعني توقيع بيرمي = طلب بيعدّي. الحارس مايصحّش يبقى تحت
    # مظلة بتبلع الأخطاء.
    if not FB_APP_SECRET:
        logger.error('فيسبوك: FB_APP_SECRET مش متظبط — كل طلبات '
                     'الويبهوك مرفوضة. ظبّطه من إعدادات تطبيق ميتا '
                     '(Settings → Basic → App Secret).')
        return jsonify({'error': 'Webhook not configured'}), 403

    sig_header = request.headers.get('X-Hub-Signature-256', '')
    expected = 'sha256=' + hmac.new(
        FB_APP_SECRET.encode(), request.data, hashlib.sha256
    ).hexdigest()
    # ⚠️ المقارنة بالبايتات مش بالنص.
    # `hmac.compare_digest` بترمي TypeError على نص فيه محارف غير
    # ASCII. المهاجم بيتحكم في الهيدر ده بالكامل، فهيدر توقيع فيه
    # حرف عربي كان بيطلّع استثناء بدل رفض نضيف. أول ما التحقق كان
    # جوه الـ`try` تحت، الاستثناء ده كان بيتحوّل لرد **200** —
    # يعني هيدر مشوّه كان بيعدّي. بالبايتات، الطول المختلف بيرجّع
    # False عادي من غير أي استثناء.
    if not hmac.compare_digest(
            sig_header.encode('utf-8', 'replace'), expected.encode()):
        logger.error('فيسبوك: التوقيع مش مطابق — اتّرفض. '
                     'راجع FB_APP_SECRET (طوله دلوقتي %d)',
                     len(FB_APP_SECRET))
        return jsonify({'error': 'Invalid signature'}), 403

    try:
        payload = request.get_json(force=True)
        leads_created = 0

        for entry in payload.get('entry', []):
            page_id = str(entry.get('id', ''))
            for change in entry.get('changes', []):
                if change.get('field') != 'leadgen':
                    continue
                value = change.get('value', {})
                leadgen_id = value.get('leadgen_id')
                form_id = str(value.get('form_id', ''))

                # ابحث عن الحملة المرتبطة بهذا الـ Page + Form
                q = db.table('ad_campaigns').select('*').eq(
                    'facebook_page_id', page_id
                )
                if form_id:
                    q = q.eq('facebook_form_id', form_id)
                camp_result = q.limit(1).execute()

                # لو مفيش form_id match، جرب page_id بس
                if not camp_result.data and form_id:
                    camp_result = db.table('ad_campaigns').select('*').eq(
                        'facebook_page_id', page_id
                    ).is_('facebook_form_id', 'null').limit(1).execute()

                campaign = camp_result.data[0] if camp_result.data else None

                if not leadgen_id:
                    logger.warning('meta: حدث leadgen من غير leadgen_id — %r', value)
                    continue

                # ── ١. سجّل اللي وصل قبل أي معالجة ──
                # ⚠️ `leadgen_id` عمود UNIQUE. لو ميتا بعتت نفس
                # الحدث تاني (وبتعمل كده مع كل إعادة محاولة)،
                # الإدخال بيفشل هنا وبنعدّي — من غير ليد مكرر.
                try:
                    db.table('meta_leadgen_events').insert({
                        'leadgen_id': str(leadgen_id),
                        'page_id': page_id, 'form_id': form_id or None,
                        'raw': value, 'status': 'received',
                    }).execute()
                except Exception as dup:
                    logger.info('meta: الحدث %s وصل قبل كده — اتخطّى (%s)',
                                leadgen_id, dup)
                    continue

                # ── ٢. هات البيانات من Graph API ──
                lead_data = _fetch_facebook_lead(leadgen_id)
                if not lead_data:
                    # الليد وصل بس مقدرناش نجيب بياناته. **مش
                    # بيضيع** — متسجّل فوق ويقدر يتعالج تاني.
                    logger.error('meta: مقدرناش نجيب بيانات الليد %s '
                                 '(التوكن؟ الصلاحيات؟)', leadgen_id)
                    _mark_leadgen(leadgen_id, 'failed',
                                  error='Graph API مارجّعش بيانات')
                    continue

                phone = lead_data.get('phone', '')
                name = lead_data.get('name')
                email = lead_data.get('email')

                # ⚠️ الليد اللي مالوش تليفون كان بيتـ`continue` في
                # صمت. فورم ميتا ممكن تجمّع إيميل بس — فكنا بنرمي
                # عميل حقيقي ومحدش يعرف. دلوقتي بيتسجّل بحالته.
                if not phone and not email:
                    logger.warning('meta: الليد %s من غير تليفون ولا '
                                   'إيميل — الفورم بتجمّع إيه؟', leadgen_id)
                    _mark_leadgen(leadgen_id, 'no_contact', fetched=lead_data)
                    continue

                row = {
                    'phone': phone or None,
                    'phone_clean': re.sub(r'\D', '', phone) if phone else None,
                    'name': name,
                    'email': email,
                    'source': 'facebook_lead_ad',
                    'status': 'new',
                    'quality': 'warm',
                    'imported_from': f'fb_leadgen_{leadgen_id}',
                }
                # ليدز إعلانات فيسبوك تروح لموظف محدّد (محمد العدلي — المدير
                # الفعلي) بدل ما تفضل غير موزّعة. FB_LEADS_ASSIGN_TO = الـUUID
                # بتاعه. لو مش متظبّط، بتفضل غير موزّعة زي ما كانت.
                _fb_owner = os.getenv('FB_LEADS_ASSIGN_TO', '').strip()
                if _fb_owner:
                    row['assigned_to'] = _fb_owner

                if campaign:
                    row['ad_campaign_id'] = campaign['id']
                    row['utm_source'] = campaign.get('utm_source') or 'facebook'
                    row['utm_medium'] = campaign.get('utm_medium') or 'paid'
                    row['utm_campaign'] = campaign.get('utm_campaign') or campaign.get('name')
                    if campaign.get('project_id'):
                        row['project_id'] = campaign['project_id']

                try:
                    # نفس الشخص ممكن يملا فورمين إعلان. من غير الفحص ده
                    # بيتعمل ليدان وبيروحوا لمندوبين مختلفين — والعميل
                    # بياخد مكالمتين من نفس الشركة.
                    new_lead, was_created = upsert_lead(db, row)
                except Exception as ins:
                    logger.error('meta: فشل إنشاء الليد من %s: %s', leadgen_id, ins)
                    _mark_leadgen(leadgen_id, 'failed', fetched=lead_data,
                                  error=str(ins)[:500])
                    continue

                if not new_lead:
                    _mark_leadgen(leadgen_id, 'failed', fetched=lead_data,
                                  error='الإدخال رجع فاضي')
                    continue

                # ⚠️ العدّاد بيعدّ الجديد بس. لو عدّ المكرر كمان،
                # تقرير «كام ليد جابه الإعلان» بيبقى أكبر من الحقيقة
                # وتكلفة الليد بتطلع أرخص من اللي إنت دافعه فعلاً.
                if was_created:
                    leads_created += 1
                lead_id = new_lead['id']
                _mark_leadgen(leadgen_id, 'done', fetched=lead_data, lead_id=lead_id)

                if campaign:
                    with quiet('تحديث عدّاد الحملة'):
                        db.table('ad_campaigns').update({
                            'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + 1,
                            'updated_at': datetime.utcnow().isoformat(),
                        }).eq('id', campaign['id']).execute()

                # ⚠️ التوزيع بقى **دايماً**، مش لما `auto_assign`
                # تكون مفعّلة على الحملة بس. ليد إعلان مدفوع بيقعد
                # في البول محدش شايفه = فلوس اتصرفت على عميل محدش
                # كلّمه. والحملة أصلاً ممكن تكون مش متعرّفة هنا.
                _auto_assign_lead(lead_id)
                if was_created:
                    fire_webhooks('lead.created', new_lead)

        return jsonify({'status': 'ok', 'leads_created': leads_created}), 200
    except Exception as e:
        # ⚠️ **بنرد 200 حتى مع العطل.** ميتا بتعيد الإرسال على أي
        # رد مش 200، والإعادة مع عطل مستمر = نفس الحدث كذا مرة في
        # الساعة. اللي وصل متسجّل في `meta_leadgen_events` خلاص،
        # فالإعادة مش هتضيف حاجة — بس هتزوّد الضوضاء.
        logger.exception('meta webhook فشل: %s', e)
        return jsonify({'status': 'error', 'logged': True}), 200


def _fetch_facebook_lead(leadgen_id):
    """جلب بيانات الليد من Facebook Graph API باستخدام leadgen_id."""
    token = os.getenv('WHATSAPP_TOKEN') or os.getenv('FB_PAGE_ACCESS_TOKEN', '')
    if not token or not leadgen_id:
        return {}
    try:
        import requests as req_lib
        url = f"https://graph.facebook.com/v18.0/{leadgen_id}"
        resp = req_lib.get(url, params={'access_token': token}, timeout=10)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        fields = {}
        for fd in data.get('field_data', []):
            name_key = fd.get('name', '').lower()
            val = fd.get('values', [''])[0] if fd.get('values') else ''
            if 'phone' in name_key or 'mobile' in name_key:
                fields['phone'] = val
            elif 'email' in name_key:
                fields['email'] = val
            elif 'name' in name_key:
                if 'full' in name_key or name_key == 'name':
                    fields['name'] = val
                elif 'first' in name_key:
                    fields['first_name'] = val
                elif 'last' in name_key:
                    fields['last_name'] = val
        # لو فيه first + last بس مفيش full name
        if not fields.get('name') and (fields.get('first_name') or fields.get('last_name')):
            fields['name'] = f"{fields.get('first_name', '')} {fields.get('last_name', '')}".strip()
        return fields
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:8254)', exc_info=True)
        return {}


def _ingest_campaign_leads(campaign, leads_list):
    """
    تسجيل ليدز حملة — المنطق المشترك بين الويب هوك وصفحة الهبوط.
    بيرجّع الليدز اللي اتعملت جديد بس (المكرر بيتدمج في الموجود).
    """
    created = []
    for item in leads_list:
        phone = (item.get('phone') or '').strip()
        if not phone:
            continue

        phone_clean = re.sub(r'\D', '', phone)

        row = {
            'phone': phone,
            'phone_clean': phone_clean,
            'name': item.get('name') or None,
            'email': item.get('email') or None,
            'source': item.get('source') or 'webhook',
            'quality': item.get('quality') or 'unknown',
            'status': 'new',
            'ad_campaign_id': campaign['id'],
            'utm_source': campaign.get('utm_source') or item.get('utm_source'),
            'utm_medium': campaign.get('utm_medium') or item.get('utm_medium'),
            'utm_campaign': campaign.get('utm_campaign') or item.get('utm_campaign'),
            'imported_from': f"webhook_{campaign['name']}",
        }
        # الملاحظات كانت مكتوبة في توثيق الويب هوك ومابتتحفظش.
        if item.get('notes'):
            row['notes'] = item['notes']
        if item.get('project_id'):
            row['project_id'] = item['project_id']
        elif campaign.get('project_id'):
            row['project_id'] = campaign['project_id']

        new_lead, was_created = upsert_lead(db, row)
        if new_lead and was_created:
            created.append(new_lead)

            if campaign.get('auto_assign'):
                _auto_assign_lead(new_lead['id'])

            fire_webhooks('lead.created', new_lead)

    # تحديث عداد الويب هوك
    if created:
        db.table('ad_campaigns').update({
            'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + len(created),
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', campaign['id']).execute()
    return created


@app.route('/webhook/lead/<campaign_id>', methods=['POST'])
def generic_webhook_lead(campaign_id):
    """
    Generic webhook — أي منصة تقدر تبعت ليدز.
    Auth: ?key=WEBHOOK_KEY (من ad_campaigns.webhook_key)

    POST body JSON:
    {
      "phone": "05XXXXXXXX",           (مطلوب)
      "name": "Ahmed",                  (اختياري)
      "email": "a@b.com",               (اختياري)
      "source": "google_ads",           (اختياري — default: webhook)
      "quality": "warm",                (اختياري — default: unknown)
      "notes": "Interested in...",       (اختياري)
      "project_id": "uuid"              (اختياري)
    }
    """
    # المسار ده مفتوح على النت وبيقبل مفتاح في الـquery — يعني
    # قابل للتخمين بالتكرار، ولكل محاولة استعلام على القاعدة.
    # @rate_limit مابينفعش هنا لأنه بيتطلّب تسجيل دخول، فالحد بالـIP.
    if not _ip_rate_ok('webhook_lead', max_per_min=60):
        return jsonify({'error': 'Too many requests'}), 429
    try:
        # Auth by webhook key
        key = request.args.get('key', '')
        if not key:
            return jsonify({'error': 'Missing key parameter'}), 401

        camp = db.table('ad_campaigns').select('*').eq(
            'id', campaign_id
        ).eq('webhook_key', key).limit(1).execute()

        if not camp.data:
            return jsonify({'error': 'Invalid campaign ID or key'}), 403

        campaign = camp.data[0]
        body = request.get_json(force=True) or {}

        # قبول ليد واحد أو مصفوفة ليدز
        leads_list = body if isinstance(body, list) else [body]
        created = _ingest_campaign_leads(campaign, leads_list)

        return jsonify({
            'status': 'ok',
            'leads_created': len(created),
            'leads': [{'id': ld['id'], 'phone': ld['phone']} for ld in created],
        }), 201 if created else 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/ads/<ad_id>/webhook', methods=['POST'])
@require_marketing
@audit_log('webhook_key_generate')
def generate_webhook_key(ad_id):
    """توليد أو تجديد مفتاح الويب هوك لحملة إعلانية."""
    try:
        import secrets
        new_key = secrets.token_urlsafe(32)
        result = db.table('ad_campaigns').update({
            'webhook_key': new_key,
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', ad_id).execute()
        if not result.data:
            return error_response('الحملة غير موجودة', 404)
        base_url = request.host_url.rstrip('/')
        return success_response({
            'webhook_key': new_key,
            'webhook_url': f"{base_url}/webhook/lead/{ad_id}?key={new_key}",
            'facebook_webhook_url': f"{base_url}/webhook/facebook",
        }, 'تم توليد مفتاح الويب هوك ✅')
    except Exception as e:
        return error_response(f"Webhook Key Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>/webhook', methods=['GET'])
@require_marketing
def get_webhook_info(ad_id):
    """عرض معلومات الويب هوك لحملة إعلانية."""
    try:
        camp = db.table('ad_campaigns').select(
            'id,name,webhook_key,facebook_page_id,facebook_form_id,auto_assign,webhook_leads_count'
        ).eq('id', ad_id).single().execute()
        if not camp.data:
            return error_response('الحملة غير موجودة', 404)
        base_url = request.host_url.rstrip('/')
        data = camp.data
        data['webhook_url'] = f"{base_url}/webhook/lead/{ad_id}?key={data.get('webhook_key', 'GENERATE_KEY_FIRST')}"
        data['facebook_webhook_url'] = f"{base_url}/webhook/facebook"
        return success_response(data)
    except Exception as e:
        return error_response(f"Webhook Info Error: {str(e)}", 500)


@app.route('/api/admin/ads/<ad_id>/webhook', methods=['PATCH'])
@require_marketing
@audit_log('webhook_settings_update')
def update_webhook_settings(ad_id):
    """تحديث إعدادات الويب هوك (Facebook IDs, auto_assign)."""
    try:
        body = request.get_json() or {}
        updates = {}
        if 'facebook_page_id' in body:
            updates['facebook_page_id'] = body['facebook_page_id'] or None
        if 'facebook_form_id' in body:
            updates['facebook_form_id'] = body['facebook_form_id'] or None
        if 'auto_assign' in body:
            updates['auto_assign'] = bool(body['auto_assign'])
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)
        updates['updated_at'] = datetime.utcnow().isoformat()
        result = db.table('ad_campaigns').update(updates).eq('id', ad_id).execute()
        if not result.data:
            return error_response('الحملة غير موجودة', 404)
        return success_response(result.data[0], 'تم تحديث إعدادات الويب هوك ✅')
    except Exception as e:
        return error_response(f"Webhook Settings Error: {str(e)}", 500)


# ==================== EMAIL / CALENDAR / INVOICING ====================

@app.route('/api/notifications/email', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@rate_limit('email_send', max_per_min=30)
def send_email_notification():
    """إرسال إيميل لعميل + تسجيله في email_log."""
    data = request.json or {}
    to = (data.get('to') or '').strip()
    subject = (data.get('subject') or '').strip()
    body = data.get('body') or ''
    if not to or not subject:
        return error_response('to و subject مطلوبين', 400)
    res = email_client.send_email(to, subject, body, data.get('html'))
    status = 'sent' if res.get('ok') else ('skipped' if res.get('skipped') else 'failed')
    with quiet():
        db.table('email_log').insert({
            'lead_id': data.get('lead_id'), 'to_email': to, 'subject': subject,
            'body': body[:5000], 'status': status, 'sent_by': request.user_id,
        }).execute()
    if res.get('skipped'):
        return error_response('الإيميل غير مفعّل — ظبّط إعدادات SMTP', 503)
    if not res.get('ok'):
        return error_response(f"فشل الإرسال: {res.get('error')}", 502)
    return success_response(res, 'تم إرسال الإيميل')


@app.route('/api/leads/<lead_id>/emails', methods=['GET'])
@require_auth
def lead_emails(lead_id):
    """سجل المراسلات بالإيميل لليد."""
    blocked = lead_guard(lead_id)
    if blocked:
        return blocked
    try:
        rows = db.table('email_log').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(100).execute()
        return success_response({'emails': rows.data or []})
    except Exception:
        return success_response({'emails': []})


@app.route('/api/calendar/events', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_calendar_event():
    """إنشاء اجتماع في Google Calendar."""
    data = request.json or {}
    summary = (data.get('summary') or '').strip()
    start = data.get('start')
    end = data.get('end')
    if not summary or not start or not end:
        return error_response('summary و start و end مطلوبين', 400)
    res = calendar_client.create_event(
        summary, start, end,
        description=data.get('description'),
        attendees=data.get('attendees') or [],
    )
    if res.get('skipped'):
        return error_response('التقويم غير مفعّل — ظبّط GOOGLE_CALENDAR_TOKEN', 503)
    if not res.get('ok'):
        return error_response(f"فشل: {res.get('error')}", 502)
    return success_response(res, 'تم إنشاء الاجتماع')


def _invoice_compute(items):
    """احسب subtotal/total من العناصر."""
    subtotal = 0.0
    for it in items or []:
        try:
            subtotal += float(it.get('qty', 1)) * float(it.get('price', 0))
        except (TypeError, ValueError):
            logger.debug('عطل مكتوم في app.py:8489', exc_info=True)
            continue
    return round(subtotal, 2)


@app.route('/api/invoices', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('invoice_create', 'invoice')
def create_invoice():
    """إنشاء فاتورة."""
    data = request.json or {}
    client_name = (data.get('client_name') or '').strip()
    if not client_name:
        return error_response('client_name مطلوب', 400)
    items = data.get('items') or []
    subtotal = _invoice_compute(items)
    tax_rate = float(data.get('tax_rate', 0) or 0)
    tax = round(subtotal * tax_rate / 100.0, 2)
    total = round(subtotal + tax, 2)
    invoice_no = data.get('invoice_no') or ('INV-' + datetime.utcnow().strftime('%Y%m%d-%H%M%S'))
    try:
        row = db.table('invoices').insert({
            'invoice_no': invoice_no, 'lead_id': data.get('lead_id'),
            'client_name': client_name, 'client_email': data.get('client_email'),
            'items': items, 'subtotal': subtotal, 'tax': tax, 'total': total,
            'currency': data.get('currency', 'AED'), 'status': 'draft',
            'issued_by': request.user_id, 'due_date': data.get('due_date'),
        }).execute()
        return success_response((row.data or [{}])[0], 'تم إنشاء الفاتورة')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/invoices', methods=['GET'])
@check_role(['admin', 'manager', 'sales_agent'])
def list_invoices():
    try:
        q = db.table('invoices').select('*').order('created_at', desc=True).limit(200)
        status = request.args.get('status')
        if status:
            q = q.eq('status', status)
        rows = q.execute()
        return success_response({'invoices': rows.data or []})
    except Exception:
        return success_response({'invoices': []})

@app.route('/api/invoices/<invoice_id>', methods=['GET'])
@check_role(['admin', 'manager', 'sales_agent'])
def get_invoice(invoice_id):
    try:
        row = db.table('invoices').select('*').eq('id', invoice_id).single().execute()
        if not row.data:
            return error_response('الفاتورة غير موجودة', 404)
        return success_response(row.data)
    except Exception:
        return error_response('الفاتورة غير موجودة', 404)


@app.route('/api/invoices/<invoice_id>/status', methods=['PATCH'])
@check_role(['admin', 'manager'])
@audit_log('invoice_status', 'invoice')
def update_invoice_status(invoice_id):
    data = request.json or {}
    status = data.get('status')
    if status not in ('draft', 'sent', 'paid', 'cancelled'):
        return error_response('status غير صالح', 400)
    try:
        db.table('invoices').update({'status': status}).eq('id', invoice_id).execute()
        return success_response({'status': status}, 'تم التحديث')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/invoices/<invoice_id>/html', methods=['GET'])
@check_role(['admin', 'manager', 'sales_agent'])
def invoice_html(invoice_id):
    """عرض الفاتورة كـ HTML (قابل للطباعة / حفظ PDF من المتصفح)."""
    try:
        inv = db.table('invoices').select('*').eq('id', invoice_id).single().execute().data
    except Exception:
        inv = None
    if not inv:
        return error_response('الفاتورة غير موجودة', 404)
    rows = ''.join(
        f"<tr><td>{i.get('desc','')}</td><td>{i.get('qty',1)}</td>"
        f"<td>{i.get('price',0)}</td><td>{float(i.get('qty',1))*float(i.get('price',0)):.2f}</td></tr>"
        for i in (inv.get('items') or [])
    )
    cur = inv.get('currency', 'AED')
    # ⚠️ الفاتورة بتتولّد على السيرفر، فمحرّك الترجمة اللي في
    # المتصفح عمره ما بيشوفها. بتمشي على لغة الموظف اللي فاتحها —
    # هو اللي بيطبعها ويبعتها. واتجاه الصفحة بيتقلب معاها، لأن
    # فاتورة إنجليزي في تخطيط RTL بتطلع مبعثرة.
    _en = lang_of(request.user_id) == 'en'
    L = {
        'dir': 'ltr' if _en else 'rtl',
        'lang': 'en' if _en else 'ar',
        'align': 'left' if _en else 'right',
        'tot_align': 'right' if _en else 'left',
        'font': "Arial,'IBM Plex Sans Arabic'" if _en else "'IBM Plex Sans Arabic',Arial",
        'invoice': 'Invoice' if _en else 'فاتورة',
        'no': 'No' if _en else 'رقم',
        'date': 'Date' if _en else 'التاريخ',
        'client': 'Client' if _en else 'العميل',
        'item': 'Item' if _en else 'البند',
        'qty': 'Qty' if _en else 'الكمية',
        'price': 'Price' if _en else 'السعر',
        'line': 'Total' if _en else 'الإجمالي',
        'subtotal': 'Subtotal' if _en else 'المجموع',
        'tax': 'VAT' if _en else 'الضريبة',
        'grand': 'Total' if _en else 'الإجمالي',
    }
    html = f"""<!doctype html><html dir="{L['dir']}" lang="{L['lang']}"><head><meta charset="utf-8">
<title>{L['invoice']} {inv.get('invoice_no','')}</title>
<style>body{{font-family:{L['font']};padding:32px;color:#1a1a1a}}
h1{{color:#D4A847}}table{{width:100%;border-collapse:collapse;margin:16px 0}}
td,th{{border:1px solid #ddd;padding:8px;text-align:{L['align']}}}th{{background:#faf6ec}}
.tot{{text-align:{L['tot_align']};font-size:18px;font-weight:bold}}</style></head><body>
<h1>AL SAEB — {L['invoice']}</h1>
<p>{L['no']}: <b>{inv.get('invoice_no','')}</b> · {L['date']}: {(inv.get('created_at') or '')[:10]}</p>
<p>{L['client']}: <b>{inv.get('client_name','')}</b> {('· ' + inv['client_email']) if inv.get('client_email') else ''}</p>
<table><thead><tr><th>{L['item']}</th><th>{L['qty']}</th><th>{L['price']}</th><th>{L['line']}</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class="tot">{L['subtotal']}: {inv.get('subtotal',0)} {cur} · {L['tax']}: {inv.get('tax',0)} {cur}</p>
<p class="tot">{L['grand']}: {inv.get('total',0)} {cur}</p>
</body></html>"""
    return Response(html, mimetype='text/html')


# ==================== HEALTH CHECK ====================

# ==================== KEEP-ALIVE & DATA RETENTION (stay on free tier) ====================

@app.route('/api/keepalive', methods=['GET'])
def keepalive():
    """نبضة بتلمس الداتابيز عشان مشروع Supabase المجاني مايقفش بعد أسبوع خمول.
    اربطها بنبضة مجانية خارجية (cron-job.org / GitHub Actions) كل ٣-٤ أيام."""
    db_ok = False
    try:
        db.table('employees').select('id').limit(1).execute()
        db_ok = True
    except Exception:
        db_ok = False
    return jsonify({
        'status': 'ok' if db_ok else 'degraded',
        'db': db_ok,
        'timestamp': datetime.utcnow().isoformat(),
    })


@app.route('/api/admin/cleanup', methods=['POST'])
def admin_cleanup():
    """تنظيف دوري للجداول التقيلة (رسائل + لوجز قديمة) عشان الداتا تفضل صغيرة
    تحت حد الـ500 ميجا المجاني. محمي بـ CRON_SECRET (X-Cron-Secret) أو دور admin.
    Body اختياري: message_days (افتراضي 180), log_days (افتراضي 90)."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret:
        return error_response('CRON_SECRET غير مضبوط — لازم تظبطه قبل تشغيل التنظيف', 400)
    if request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)
    from datetime import timedelta
    body = request.get_json(silent=True) or {}
    msg_days = int(body.get('message_days') or 180)
    log_days = int(body.get('log_days') or 90)
    msg_cutoff = (datetime.utcnow() - timedelta(days=msg_days)).isoformat()
    log_cutoff = (datetime.utcnow() - timedelta(days=log_days)).isoformat()

    targets = [
        ('whatsapp_messages', msg_cutoff),
        ('bot_messages', msg_cutoff),
        ('admin_audit_log', log_cutoff),
    ]
    cleaned = {}
    for table, cutoff in targets:
        try:
            db.table(table).delete().lt('created_at', cutoff).execute()
            cleaned[table] = f'deleted < {cutoff[:10]}'
        except Exception as e:
            cleaned[table] = f'skipped: {e}'

    #  ⚠️ `rate_limit_log` مكانش في التنظيف خالص.
    #
    #  الدالة `cleanup_rate_limit_log()` موجودة في السكيما من الأصل
    #  ومحدش كان بينده عليها من بايثون. مش مشكلة دلوقتي لأن
    #  `RATE_LIMIT_BACKEND=memory`، فالجدول فاضي. لكن لحظة ما يتحوّل
    #  لـ`db` (وده المفروض في الإنتاج — التعليق في `core.py` بيقولها)،
    #  الجدول ياخد **صف لكل طلب محدود** ويكبر للأبد.
    #
    #  محتواه لازمه **دقيقة واحدة** بس (نافذة الحد)، فبنسيب ٥ دقايق
    #  هامش أمان مش ٩٠ يوم زي باقي اللوجز.
    try:
        db.rpc('cleanup_rate_limit_log', {'p_keep_seconds': 300}).execute()
        cleaned['rate_limit_log'] = 'deleted older than 5 min'
    except Exception as e:
        cleaned['rate_limit_log'] = f'skipped: {e}'
    return success_response({
        'cleaned': cleaned, 'message_days': msg_days, 'log_days': log_days,
    }, message='تم التنظيف')


# ==================== LIVE CHAT ====================
#
# شات مباشر بين أي موظف وأي موظف — سيلز، مدير، أدمن، أونر، كل حد
# مع كل حد. طلب حسين صراحةً: **مفيش أرشيف دائم خالص**. الرسالة
# بتتمسح بعد ٢٤ ساعة بالظبط (`/api/chat/purge`، كرون كل ساعة) —
# مش تصنيف أو نقل لمكان تاني، حذف فعلي من القاعدة ومن القرص لو
# فويس نوت. القراءة والإرسال بتفلتر بآخر ٢٤ ساعة برضه كطبقة حماية
# تانية، فحتى لو الكرون اتأخر، محدش يشوف رسالة أقدم من يوم.


def _platform_of(user_agent):
    """موبايل ولا كمبيوتر، وأنهي نظام — من الـUser-Agent.

    ⚠️ سقفها هنا: مفيش فرق حقيقي بين لابتوب وديسكتوب في الـUser-Agent
    — المتصفح مابيقولوش، فمستحيل نعرفه من غير تطبيق مخصّص بيسأل
    الجهاز مباشرة. اللي نقدر نقوله بثقة: موبايل ولا لأ، والنظام."""
    ua = (user_agent or '').lower()
    if not ua:
        return None
    mobile = any(k in ua for k in ('android', 'iphone', 'ipad', 'mobile'))
    if 'android' in ua:
        os_name = 'Android'
    elif 'iphone' in ua or 'ipad' in ua or 'ios' in ua:
        os_name = 'iOS'
    elif 'windows' in ua:
        os_name = 'Windows'
    elif 'mac os' in ua or 'macintosh' in ua:
        os_name = 'macOS'
    elif 'linux' in ua:
        os_name = 'Linux'
    else:
        os_name = None
    return {'mobile': mobile, 'os': os_name}


@app.route('/api/chat/conversations', methods=['GET'])
@require_auth
def chat_conversations():
    """كل الموظفين النشطين (غير نفسك) + آخر رسالة بينكم لو موجودة +
    حالة أونلاين/آخر ظهور/نوع الجهاز — نفس فكرة واتساب."""
    try:
        cutoff = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        emps = db.table('employees').select(
            'id, full_name, role, avatar_color, avatar_url, last_seen_at'
        ).eq('is_active', True).neq('id', request.user_id).order('full_name').execute().data or []
        # ⚠️ request.user_id جاي من الـJWT (آمن)، بس بيتشابك خام برضه
        # عشان `.or_()` بياخد التعبير كسترنج واحد — لازم يتغلّف
        # بـpgrst_lit جوّه نفس السطر (فاحص test_pgrst_filter_injection
        # بيدوّر على اسم الدالة جوّه وسيط .or_() نفسه، مش في متغيّر
        # اتحسب فوق).
        msgs = db.table('chat_messages').select(
            'sender_id, receiver_id, content, voice_url, file_url, file_name, created_at, delivered_at'
        ).gte('created_at', cutoff).or_(
            f'sender_id.eq.{pgrst_lit(request.user_id)},'
            f'receiver_id.eq.{pgrst_lit(request.user_id)}'
        ).order('created_at', desc=True).limit(500).execute().data or []
        last_by_peer = {}
        for m in msgs:
            peer = m['receiver_id'] if m['sender_id'] == request.user_id else m['sender_id']
            if peer not in last_by_peer:
                last_by_peer[peer] = m

        # آخر جهاز استخدمه كل موظف — نوع تقريبي (موبايل/كمبيوتر) من
        # الـUser-Agent. ⚠️ ده أقصى دقة ممكنة من غير تطبيق مخصّص:
        # الفرق بين لابتوب وديسكتوب مش موجود في الـUser-Agent أصلاً،
        # النظام مايعرفوش. اللي بنعرفه فعلاً: موبايل ولا لأ، والنظام
        # (ويندوز/ماك/أندرويد/iOS) والمتصفح.
        devices = {}
        with quiet('جلب آخر جهاز لكل موظف', level='debug'):
            emp_ids = [e['id'] for e in emps]
            rows = db.table('account_devices').select(
                'employee_id, user_agent, last_seen'
            ).in_('employee_id', emp_ids).order('last_seen', desc=True).execute().data or []
            for r in rows:
                if r['employee_id'] not in devices:
                    devices[r['employee_id']] = _platform_of(r.get('user_agent'))

        now = datetime.utcnow()
        out = []
        for e in emps:
            lm = last_by_peer.get(e['id'])
            preview = None
            if lm:
                preview = (lm.get('content')
                           or ('🎙️ رسالة صوتية' if lm.get('voice_url') else None)
                           or (('📎 ' + lm['file_name']) if lm.get('file_name') else
                               ('📎 ملف' if lm.get('file_url') else None)))
            is_online = False
            minutes_ago = None
            if e.get('last_seen_at'):
                with quiet('حساب حالة الأونلاين', level='debug'):
                    ls = datetime.fromisoformat(
                        e['last_seen_at'].replace('Z', '+00:00')).replace(tzinfo=None)
                    minutes_ago = int((now - ls).total_seconds() / 60)
                    is_online = minutes_ago < 2
            out.append({
                **e, 'last_message': preview, 'last_at': lm['created_at'] if lm else None,
                'is_online': is_online, 'minutes_ago': minutes_ago,
                'device': devices.get(e['id']),
                # ⚠️ لازم عشان الواجهة تفرّق «رسالة وصلتني» عن «أنا اللي
                # بعتها من جهاز تاني» — من غيرها إشعار داخل الصفحة كان
                # هيدّي تنبيه على رسالتك انت نفسك.
                'last_from_me': (lm.get('sender_id') == request.user_id) if lm else None,
            })
        out.sort(key=lambda x: x['last_at'] or '', reverse=True)
        # ✓✓ رمادي = وصلت لجهاز المستلم. النبضة دي هي إشارة «التطبيق
        # مفتوح عنده» — نفس معنى الصحّين في واتساب: وصلت للجهاز، مش
        # اتقرت. القراءة بتتعلّم لما يفتح المحادثة نفسها.
        if any(m.get('receiver_id') == request.user_id and not m.get('delivered_at')
               for m in msgs):
            with quiet('تعليم رسائل الشات كواصلة', level='debug'):
                db.table('chat_messages').update({
                    'delivered_at': datetime.utcnow().isoformat()
                }).eq('receiver_id', request.user_id).is_(
                    'delivered_at', 'null').gte('created_at', cutoff).execute()
        return success_response({'conversations': out})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/messages/<other_id>', methods=['GET'])
@require_auth
def chat_messages_get(other_id):
    """محادثتك مع موظف بعينه — آخر ٢٤ ساعة بس، ٥٠٠ رسالة أقصى."""
    try:
        cutoff = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        me = request.user_id
        # ⚠️ `other_id` جاي من مسار الـURL — أي موظف مسجّل دخول يقدر
        # يحط فيه أي نص، مش UUID بالضرورة. من غير الغلاف، حد كان
        # يقدر يكتب فلتر PostgREST كامل بدل ID ويقرا شات مش بتاعه.
        rows = db.table('chat_messages').select('*').gte('created_at', cutoff).or_(
            f'and(sender_id.eq.{pgrst_lit(me)},receiver_id.eq.{pgrst_lit(other_id)}),'
            f'and(sender_id.eq.{pgrst_lit(other_id)},receiver_id.eq.{pgrst_lit(me)})'
        ).order('created_at').limit(500).execute().data or []
        # فتح المحادثة = قراءة. بنعلّم اللي جايلي منه بس (مش اللي أنا
        # باعته)، واللي لسه مش متعلّم — عشان مانكتبش على القاعدة كل
        # ٣ ثواني مع كل نبضة تحديث.
        if any(m.get('receiver_id') == me and not m.get('read_at') for m in rows):
            with quiet('تعليم رسائل الشات كمقروءة', level='debug'):
                # ⚠️ `read_at` بس. لو كتبنا `delivered_at` هنا كمان
                # هنمسح وقت الوصول الحقيقي بوقت متأخر عنه. الواجهة
                # بتعتبر «اتقرت» بتتضمّن «وصلت» — فمفيش داعي.
                db.table('chat_messages').update({
                    'read_at': datetime.utcnow().isoformat()
                }).eq('receiver_id', me).eq('sender_id', other_id).is_('read_at', 'null').execute()
        # مؤشر «بيكتب دلوقتي» — بيتحسب حي (آخر ٦ ثواني) مش متخزّن
        # كحالة دايمة، عشان لو الطرف قفل التاب من غير ما يبعت، مايفضلش
        # عالق «بيكتب» للأبد.
        peer_typing = False
        with quiet('فحص حالة الكتابة', level='debug'):
            typing_cutoff = (datetime.utcnow() - timedelta(seconds=6)).isoformat()
            t = db.table('chat_typing').select('updated_at').eq(
                'sender_id', other_id).eq('receiver_id', me).gte(
                'updated_at', typing_cutoff).limit(1).execute().data
            peer_typing = bool(t)
        # ⚠️ لازم التوقيع هنا **وفي كل مكان بيرجّع رابط شات**، وإلا
        # الملف بيرجع 403 والمستخدم يشوف رسالة صوتية مابتشتغلش.
        # الأماكن: القراءة دي، ورد رفع الصوت، ورد رفع الملف.
        for _m in (rows or []):
            for _k in ('voice_url', 'file_url'):
                if _m.get(_k):
                    _m[_k] = sign_file_url(_m[_k], uid=request.user_id)
        return success_response({'messages': rows, 'peer_typing': peer_typing})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/typing', methods=['POST'])
@require_auth
@rate_limit('chat_typing', max_per_min=60)
def chat_typing():
    """نبضة «بيكتب دلوقتي» — الواجهة بتبعتها كل ما المستخدم يكتب،
    ومهملة/متجاهلة بعد ٦ ثواني من غيرها (شوف chat_messages_get)."""
    try:
        body = request.get_json() or {}
        receiver_id = body.get('receiver_id')
        if not receiver_id:
            return error_response('محتاجين المستلم', 400)
        db.table('chat_typing').upsert({
            'sender_id': request.user_id, 'receiver_id': receiver_id,
            'updated_at': datetime.utcnow().isoformat(),
        }, on_conflict='sender_id,receiver_id').execute()
        return success_response({})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


def _notify_chat_message(receiver_id, preview):
    """بوش نوتيفيكيشن للموبايل عند رسالة شات جديدة — نفس آلية باقي
    التنبيهات في النظام (send_push_to_employee بتوصل لتطبيق أندرويد/
    آيفون والويب برضه)، مش بس جرس داخل الصفحة."""
    with quiet():
        me = db.table('employees').select('full_name').eq(
            'id', request.user_id).single().execute().data or {}
        name = me.get('full_name') or 'زميلك'
        send_push_to_employee(receiver_id, f'💬 رسالة من {name}', preview)


def _resolve_reply_to(sender_id, receiver_id, reply_to_id):
    """بيرجّع reply_to_id لو فعلاً رسالة بين نفس الاتنين، وإلا None.

    ⚠️ من غير الفحص ده، حد يقدر يبعت reply_to_id لرسالة في محادثة
    تانية مالوش صلاحية عليها — والاقتباس هيسرّب سطر منها في محادثة
    هو طرف فيها."""
    if not reply_to_id:
        return None
    orig = db.table('chat_messages').select('id').eq('id', reply_to_id).or_(
        f'and(sender_id.eq.{pgrst_lit(sender_id)},receiver_id.eq.{pgrst_lit(receiver_id)}),'
        f'and(sender_id.eq.{pgrst_lit(receiver_id)},receiver_id.eq.{pgrst_lit(sender_id)})'
    ).limit(1).execute().data
    return reply_to_id if orig else None


@app.route('/api/chat/messages', methods=['POST'])
@require_auth
@rate_limit('chat_send', max_per_min=60)
def chat_send():
    try:
        body = request.get_json() or {}
        receiver_id = body.get('receiver_id')
        content = (body.get('content') or '').strip()[:2000]
        if not receiver_id or not content:
            return error_response('محتاجين المستلم ونص الرسالة', 400)
        target = db.table('employees').select('id').eq('id', receiver_id).eq(
            'is_active', True).limit(1).execute().data
        if not target:
            return error_response('المستلم مش موجود', 404)
        insert_row = {
            'sender_id': request.user_id, 'receiver_id': receiver_id, 'content': content,
        }
        reply_to = _resolve_reply_to(request.user_id, receiver_id, body.get('reply_to_id'))
        if reply_to:
            insert_row['reply_to_id'] = reply_to
        row = db.table('chat_messages').insert(insert_row).execute()
        _notify_chat_message(receiver_id, content[:120])
        return success_response({'message': row.data[0] if row.data else {}}, 'اتبعتت', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/messages/<msg_id>', methods=['DELETE'])
@require_auth
def chat_delete(msg_id):
    """مسح رسالة — صاحبها بس. الفويس نوت بيتمسح ملفها من القرص كمان،
    مش الصف بس، عشان مايفضلش صوت متاح على السيرفر بعد ما اتمسح."""
    try:
        row = db.table('chat_messages').select('id, sender_id, voice_url, file_url').eq(
            'id', msg_id).limit(1).execute().data
        if not row:
            return error_response('الرسالة مش موجودة', 404)
        msg = row[0]
        if str(msg.get('sender_id')) != str(request.user_id):
            return error_response('تقدر تمسح رسايلك انت بس', 403)
        for _url in (msg.get('voice_url'), msg.get('file_url')):
            if not _url:
                continue
            with quiet('حذف ملف مرفق ممسوح', level='debug'):
                rel = _url.split('/files/', 1)[-1]
                full = os.path.join(storage_local.FILE_STORAGE_PATH, rel)
                if rel and os.path.isfile(full):
                    os.remove(full)
        db.table('chat_messages').delete().eq('id', msg_id).execute()
        return success_response({'deleted': msg_id}, 'اتمسحت')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/voice', methods=['POST'])
@require_auth
@rate_limit('chat_voice', max_per_min=20)
def chat_voice():
    """فويس نوت — نفس بوابة رفع المستندات (فحص امتداد + سقف حجم)،
    بس فئة `chat_voice` منفصلة عشان الحذف بعد ٢٤ ساعة يلمس مجلدها بس."""
    try:
        receiver_id = request.form.get('receiver_id')
        duration = request.form.get('duration_sec')
        f = request.files.get('file')
        if not receiver_id or not f:
            return error_response('محتاجين المستلم وملف صوت', 400)
        target = db.table('employees').select('id').eq('id', receiver_id).eq(
            'is_active', True).limit(1).execute().data
        if not target:
            return error_response('المستلم مش موجود', 404)
        saved = storage_local.save_file(f, category='chat_voice')
        insert_row = {
            'sender_id': request.user_id, 'receiver_id': receiver_id,
            'voice_url': saved['file_url'],
            'voice_duration_sec': int(duration) if (duration or '').isdigit() else None,
        }
        reply_to = _resolve_reply_to(request.user_id, receiver_id, request.form.get('reply_to_id'))
        if reply_to:
            insert_row['reply_to_id'] = reply_to
        row = db.table('chat_messages').insert(insert_row).execute()
        _notify_chat_message(receiver_id, '🎙️ رسالة صوتية')
        _msg = row.data[0] if row.data else {}
        if _msg.get('voice_url'):
            _msg['voice_url'] = sign_file_url(_msg['voice_url'], uid=request.user_id)
        return success_response({'message': _msg}, 'اتبعتت', 201)
    except storage_local.UnsafeFileType as e:
        return error_response(str(e), 400)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/file', methods=['POST'])
@require_auth
@rate_limit('chat_file', max_per_min=20)
def chat_file():
    """رفع صورة/ملف في الشات — نفس فكرة chat_voice، فئة chat_files
    منفصلة عشان التنظيف بعد ٢٤ ساعة يلمس مجلدها بس."""
    try:
        receiver_id = request.form.get('receiver_id')
        f = request.files.get('file')
        if not receiver_id or not f:
            return error_response('محتاجين المستلم وملف', 400)
        target = db.table('employees').select('id').eq('id', receiver_id).eq(
            'is_active', True).limit(1).execute().data
        if not target:
            return error_response('المستلم مش موجود', 404)
        orig_name = f.filename or 'ملف'
        saved = storage_local.save_file(f, category='chat_files')
        insert_row = {
            'sender_id': request.user_id, 'receiver_id': receiver_id,
            'file_url': saved['file_url'], 'file_name': orig_name[:200],
            'file_type': saved.get('mime_type') or '', 'file_size': saved.get('file_size'),
        }
        reply_to = _resolve_reply_to(request.user_id, receiver_id, request.form.get('reply_to_id'))
        if reply_to:
            insert_row['reply_to_id'] = reply_to
        row = db.table('chat_messages').insert(insert_row).execute()
        _notify_chat_message(receiver_id, '📎 ' + orig_name[:100])
        _msg = row.data[0] if row.data else {}
        if _msg.get('file_url'):
            _msg['file_url'] = sign_file_url(_msg['file_url'], uid=request.user_id)
        return success_response({'message': _msg}, 'اتبعتت', 201)
    except storage_local.UnsafeFileType as e:
        return error_response(str(e), 400)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/chat/purge', methods=['POST'])
def chat_purge():
    """كرون كل ساعة — بيمسح أي رسالة عمرها أكتر من ٢٤ ساعة، فويس نوت
    ملفها من القرص كمان مش القاعدة بس. محمي بـCRON_SECRET."""
    secret = os.getenv('CRON_SECRET', '')
    if not secret or not hmac.compare_digest(request.headers.get('X-Cron-Secret', ''), secret):
        return error_response('forbidden', 403)
    try:
        cutoff = (datetime.utcnow() - timedelta(hours=24)).isoformat()
        old = db.table('chat_messages').select('voice_url, file_url').lt(
            'created_at', cutoff).or_('voice_url.not.is.null,file_url.not.is.null').execute().data or []
        removed_files = 0
        for m in old:
            for _url in (m.get('voice_url'), m.get('file_url')):
                if not _url:
                    continue
                try:
                    rel = _url.split('/files/', 1)[-1]
                    if rel:
                        full = os.path.join(storage_local.FILE_STORAGE_PATH, rel)
                        if os.path.isfile(full):
                            os.remove(full)
                            removed_files += 1
                except Exception:
                    logger.debug('فشل حذف ملف مرفق منتهي', exc_info=True)
        deleted = db.table('chat_messages').delete().lt('created_at', cutoff).execute()
        with quiet('تنظيف حالة الكتابة القديمة', level='debug'):
            db.table('chat_typing').delete().lt(
                'updated_at', (datetime.utcnow() - timedelta(hours=1)).isoformat()).execute()
        return success_response({'deleted_rows': len(deleted.data or []), 'deleted_files': removed_files})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== RUN ====================


# ==================== FILE SERVING (production + dev) ====================
import os as _os
_storage_path = _os.path.abspath(_os.getenv('FILE_STORAGE_PATH', 'uploads'))
_files_url = _os.getenv('FILE_STORAGE_URL', '/files').rstrip('/')

# ⚠️ الصوت لازم يبقى `inline`. لو اتقدّم كـ`attachment` المتصفح
# بيعامله كتحميل: `<audio>` بيشغّل أول جزء وصل وبعدين بيقف، والتنقّل
# داخل المقطع مابيشتغلش خالص — ده كان سبب «الفويس بيسمع أول ثانيتين
# وبس». الامتدادات دي كلها ملفات وسائط مش قابلة للتنفيذ في المتصفح،
# فتقديمها inline مابيفتحش نفس باب الـHTML/SVG اللي القايمة دي أصلاً
# موجودة عشانه.
_INLINE_SAFE = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.pdf',
                '.webm', '.ogg', '.oga', '.mp3', '.wav', '.m4a', '.aac')

# البصمة الأولى لكل نوع — بتتقرا من أول بايتات الملف
_MAGIC = (
    (b'%PDF',              'application/pdf'),
    (b'\xff\xd8\xff',      'image/jpeg'),
    (b'\x89PNG\r\n\x1a\n', 'image/png'),
    (b'GIF87a',            'image/gif'),
    (b'GIF89a',            'image/gif'),
)


def _sniff_type(relpath):
    """
    نوع الملف من محتواه — للملفات اللي اتحفظت من غير امتداد.

    اسم عربي زي `الهوية.pdf` كان بيتحوّل لـ`pdf` بعد التنظيف
    (secure_filename بتمسح غير اللاتيني)، فالملف بقى بلا امتداد
    والمتصفح بيفتح صفحة بيضا. الاتصلح في الرفع الجديد، بس ده
    بينقذ اللي اترفع قبل كده.
    """
    try:
        full = os.path.join(_storage_path, relpath)
        with open(full, 'rb') as fh:
            head = fh.read(16)
    except OSError:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (app.py:8685)', exc_info=True)
        return None
    for sig, mime in _MAGIC:
        if head.startswith(sig):
            return mime
    if head[8:12] == b'WEBP':
        return 'image/webp'
    return None

# ─────────────────────────────────────────────────────────────
#  روابط موقّعة للمستندات
# ─────────────────────────────────────────────────────────────
#  المشكلة: /api/documents بيفلتر المستندات الشخصية صح (الجواز
#  والهوية والراتب لصاحبها وللأدمن بس) — بس **الملف نفسه** كان
#  مفتوح. أي حد يعرف الرابط بيتخطى الفلتر كله.
#
#  ليه توقيع مش توثيق عادي؟ المتصفح مابيبعتش هيدر Authorization
#  مع <img src> ولا مع فتح رابط في تاب جديد. فالتوقيع بيتحط في
#  الرابط نفسه وقت ما القائمة بترجع — والقائمة هي اللي بتفحص
#  الصلاحية أصلاً.
#
#  الصور والبروشورات (avatars/listings/brochures) مفتوحة زي ما
#  هي — مش بيانات حساسة وبتتعرض في <img> في كل مكان.

# ⚠️ `chat_voice/` و`chat_files/` اتضافوا (٩ سبتمبر).
#
# قبل كده كانوا محميين بصعوبة تخمين الاسم بس — ١٢ حرف hex عشوائي
# في أول اسم الملف. ٤٨ بت كفاية عمليًا ضد التخمين، بس مش حماية:
# أي رابط يتسرب (سجل بروكسي، سكرين شوت، تاريخ متصفح على جهاز
# مشترك) بيفضل شغّال للأبد ولأي حد.
#
# ورسايل الشات الصوتية والملفات بين الموظفين محتواها شخصي زي
# المستندات بالظبط.
#
# التوقيع بيخلي الرابط ينتهي بعد ساعتين ويتربط بالمسار نفسه.
_SIGNED_PREFIXES = ('documents/', 'chat_voice/', 'chat_files/')

# كانت ٨ ساعات. المشكلة إن الرابط الموقّع بيشتغل مع أي حد يحصل
# عليه — سجل المتصفح، سكرين شوت في جروب، لوج بروكسي — فمدة
# الصلاحية هي فعليًا نافذة التسريب. ساعتين بتغطي جلسة شغل عادية
# (الروابط بتتولّد كل مرة الصفحة تتفتح)، ولو خلصت الرسالة واضحة
# وبتقول اعمل تحديث. القيمة قابلة للضبط لو طلعت قصيرة عمليًا.
_SIGN_TTL = _env_num('FILE_SIGN_TTL_SECONDS', 2 * 3600, int)

# مفتاح التوقيع. الترتيب: مفتاح مخصص → مفتاح الخدمة كاحتياطي.
# مفيش قيمة افتراضية ثابتة: مفتاح مكتوب في الكود معناه إن أي حد
# يقرا الريبو يزوّر توقيع لأي مستند. لو الاتنين ناقصين والنظام
# في وضع الإنتاج، الإقلاع بيقف — أحسن من نظام شغّال بحماية وهمية.
_FILE_SIGN_KEY_RAW = (
    os.getenv('FILE_SIGN_KEY')
    or os.getenv('SUPABASE_SERVICE_KEY', '')
).strip()

if not _FILE_SIGN_KEY_RAW:
    if os.getenv('FLASK_ENV', '').lower() == 'production':
        raise RuntimeError(
            'FILE_SIGN_KEY مطلوب في الإنتاج — من غيره روابط المستندات '
            'الشخصية مش محميّة. ولّد واحد: python -c "import secrets;'
            'print(secrets.token_hex(32))"'
        )
    # خارج الإنتاج: مفتاح عشوائي لكل تشغيل. الروابط بتبطل بعد
    # إعادة التشغيل، وده مقبول في التطوير ومابيسربش حاجة.
    _FILE_SIGN_KEY_RAW = secrets.token_hex(32)
    logger.warning('FILE_SIGN_KEY مش مضبوط — اتولّد مفتاح مؤقت لهذه الجلسة')

_FILE_SIGN_KEY = _FILE_SIGN_KEY_RAW.encode()


def _file_sig(relpath, exp, uid=''):
    return hmac.new(
        _FILE_SIGN_KEY, f'{relpath}:{exp}:{uid}'.encode(), hashlib.sha256
    ).hexdigest()[:32]


def sign_file_url(file_url, ttl=_SIGN_TTL, uid=None):
    """بيضيف توقيع للرابط لو الملف من فئة محمية.

    الرابط اللي فيه `?` كان بيترجع زي ما هو من غير توقيع — يعني أي
    مستند اتخزّن رابطه بـquery كان بيتقدّم مكشوف. دلوقتي بنشيل
    الـquery القديم ونوقّع المسار النضيف.

    `uid` (اختياري) — بيتحط جوّه التوقيع نفسه، مش مجرد باراميتر
    زيادة. لو حد غيّره في الرابط التوقيع بيبوظ. الغرض: `serve_uploaded_file`
    يعرف يسجّل **مين فعليًا فتح المستند** من غير Authorization هيدر
    (المتصفح مابيبعتوش مع `<a href>` عادي) — عشان تقرير «مين حمّل إيه».
    """
    if not file_url:
        return file_url
    base = file_url.split('?', 1)[0]
    rel = base.split(_files_url + '/', 1)[-1].lstrip('/')
    if not rel.startswith(_SIGNED_PREFIXES):
        return file_url
    exp = int(time.time()) + ttl
    uid_part = str(uid) if uid else ''
    qs = f'exp={exp}&sig={_file_sig(rel, exp, uid_part)}'
    if uid_part:
        qs += f'&uid={uid_part}'
    return f'{base}?{qs}'


@app.route(_files_url + '/<path:relpath>')
def serve_uploaded_file(relpath):
    """
    تقديم الملفات المرفوعة.

    الفئات المحمية محتاجة توقيع صالح. الباقي مفتوح (صور وبروشورات).

    الرفع بقى مفلتر بالامتداد (storage_local)، بس الملفات اللي
    اترفعت **قبل** الفلترة لسه موجودة على القرص. فبنجبر تحميلها
    بدل عرضها، ماعدا الصور والـPDF — كده أي HTML قديم بينزل كملف
    مش بيتنفّذ في المتصفح.
    """
    if relpath.startswith(_SIGNED_PREFIXES):
        try:
            exp = int(request.args.get('exp', 0))
        except ValueError:
            exp = 0
        sig = request.args.get('sig', '')
        uid = request.args.get('uid', '')
        if exp < time.time():
            return error_response('انتهت صلاحية الرابط — افتح المستند من النظام', 403)
        if not hmac.compare_digest(sig, _file_sig(relpath, exp, uid)):
            return error_response('رابط غير صالح', 403)
        # ⚠️ ده أول تسجيل فعلي لـ«مين فتح مستند إمتى» في النظام —
        # مفيش جدول لعمليات التنزيل قبل كده خالص. `uid` جاي من داخل
        # التوقيع نفسه (مش هيدر ممكن يتلغى)، فهو نفس اللي طلب الرابط
        # فعلًا من `/api/documents` أو `/api/personal-records/*`.
        #
        # ⚠️ الفعل اتسمّى `document_downloaded` و`admin_id` بيتحط
        # فيه `uid` — يعني السجل بيقول «فلان حمّل الملف ده». وده
        # **مش** اللي احنا عارفينه.
        #
        # الرابط الموقّع بيشتغل مع أي حد يوصله: لينك اتبعت في واتساب،
        # سكرين شوت، سجل متصفح على جهاز مشترك. التوقيع بيثبت إن
        # الرابط اتولّد لـ`uid` — مش إن `uid` هو اللي فتحه.
        #
        # الفرق ده مهم لأن ده سجل تدقيق: لو اتسأل عنه في تحقيق،
        # «حمّل» بتتقري كدليل، و«الرابط بتاعه» بتتقري كقرينة. الأولى
        # ممكن تودّي موظف بريء في داهية.
        #
        # الاسم بقى بيقول اللي حصل بالظبط، و`details` بتوضّح الفرق
        # لأي حد يقرا السجل بعدين.
        if uid:
            with quiet('تسجيل تنزيل مستند', level='debug'):
                db.table('admin_audit_log').insert({
                    'admin_id': uid, 'action': 'document_link_opened',
                    'target_type': 'document_file', 'target_id': None,
                    'details': {
                        'path': relpath,
                        'note': ('الرابط الموقّع اتولّد لصاحب الحساب ده. '
                                 'الرابط بيشتغل مع أي حد يوصله، فده مش '
                                 'إثبات إنه هو اللي فتحه.'),
                    },
                }).execute()

    resp = send_from_directory(_storage_path, relpath)

    low = relpath.lower()
    if low.endswith(_INLINE_SAFE):
        # الصور والـPDF تتعرض في المتصفح — ده اللي المستخدم متوقعه
        resp.headers['Content-Disposition'] = 'inline'
    else:
        # أي حاجة تانية تتحمّل: ملف HTML قديم مايتنفّذش في المتصفح
        resp.headers['Content-Disposition'] = 'attachment'

    # نوع الملف: من الامتداد أولاً، ولو مفيش امتداد نقرا أول بايتات
    # من الملف. ده ضروري للملفات اللي اترفعت قبل إصلاح الامتداد —
    # اسمها بقى زي `abc_pdf` من غير نقطة، والمتصفح مش عارف يعرضها.
    guessed = mimetypes.guess_type(relpath)[0] or _sniff_type(relpath)
    # ⚠️ `.webm` بيترجم لـ`video/webm` — والرسايل الصوتية بتتسجّل
    # webm صوت بس. المتصفح بيتعامل معاها كفيديو، وبيقرا مقدار
    # صغير ويقف. أي حاجة جوّه `chat_voice/` صوت بحكم المسار.
    if relpath.startswith('chat_voice/') and guessed and guessed.startswith('video/'):
        guessed = 'audio/' + guessed.split('/', 1)[1]
    if guessed:
        resp.headers['Content-Type'] = guessed
        if guessed.startswith('image/') or guessed == 'application/pdf':
            resp.headers['Content-Disposition'] = 'inline'

    resp.headers['X-Content-Type-Options'] = 'nosniff'
    # sandbox كان بيمنع عرض الـPDF جوه المتصفح — بنشيله ونكتفي
    # بمنع السكربتات، وده كافي للصور والـPDF
    resp.headers['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; object-src 'self'"
    resp.headers['Cache-Control'] = 'private, max-age=300'
    return resp


@app.route('/api/_clientlog', methods=['POST'])
def _client_error_log():
    """تسجيل أخطاء الواجهة. محدود بمعدّل بالـ IP + حجم ملف أقصى عشان محدش يملّي القرص."""
    if not _ip_rate_ok('clientlog', max_per_min=20):
        return ('', 429)
    try:
        import time as _t
        body = request.get_data(as_text=True) or ''
        # ⚠️ `/var/log/` جوّه الكونتينر بيتمسح مع كل نشر — ونشرنا ١٥ مرة
        # في يوم واحد. `/app/uploads` مربوط على القرص (`docker-compose`)
        # فالسجل بيعيش. من غير كده الأخطاء اللي بنجمّعها بتضيع قبل ما
        # حد يبصلها — نفس العطل اللي كان في تقارير الـCSP.
        _dir = os.getenv('FILE_STORAGE_PATH', '/app/uploads')
        path = os.path.join(_dir, 'clienterr.log') if os.path.isdir(_dir) \
            else '/var/log/alsaeb-clienterr.log'
        # لو الملف كبر عن 20 ميجا نفضّيه (log rotation بسيط)
        with quiet():
            if os.path.exists(path) and os.path.getsize(path) > 20 * 1024 * 1024:
                os.replace(path, path + '.1')
        # ⚠️ **مين اللي البلاغ ده بتاعه؟**
        #
        # السجل كان بيكتب الجهاز والمنصة بس. لما وصلت شكوى «الجلسة
        # بتنتهي»، لقينا ٥ فشل من iPhone 17 و٤ من SM-A055F — ومفيش
        # أي طريقة نعرف بيها دول تليفونات مين. اضطرينا نستنتج من وقت
        # الفشل مقابل آخر ظهور للموظف، وده ترجيح مش دليل.
        #
        # الاسم بيتحل من التوكن لو مبعوت. من غير توثيق؟ بيتكتب زي ما
        # هو — المسار ده لازم يفضل شغّال حتى قبل تسجيل الدخول، لأن
        # أعطال الدخول نفسها بتتبلّغ منه.
        _who = ''
        with quiet():
            _tok = request.headers.get('Authorization', '').replace('Bearer ', '')
            if _tok:
                _u = _verify_token_cached(_tok)
                if _u:
                    _e = db.table('employees').select('full_name').eq(
                        'id', _u[0]).single().execute()
                    _who = ' | ' + ((_e.data or {}).get('full_name') or _u[0])
        with open(path, 'a') as _f:
            _f.write(_t.strftime('%Y-%m-%d %H:%M:%S') + _who + ' | ' + body[:2000] + '\n')

        # ══════════════════════════════════════════════════════════
        #  إنذار: الواجهة وقعت عند موظف حقيقي
        # ══════════════════════════════════════════════════════════
        #
        #  ⚠️ دي **أهم إشارة في النظام كله**، لأنها العيلة الوحيدة
        #  اللي بتفشل من غير أي أثر في السيرفر: استثناء في المتصفح،
        #  زرار ميت، شاشة واقفة. الباك إند شايف كل الطلبات ناجحة
        #  والموظف قدامه شاشة مش شغّالة.
        #
        #  ده بالظبط عطل ٨ سبتمبر: ٣١٧ زرار ميت، صفر أثر في أي لوج
        #  سيرفر، ويوم كامل قبل ما حد ياخد باله.
        #
        #  **ومش هيبعت عمّال على بطّال:** البصمة = الرسالة من غير أي
        #  أرقام + الملف. يعني نفس العطل عند ١٥ موظف وعلى ١٠٠ ليد =
        #  رسالة واحدة. والكتم ٣٠ دقيقة لكل بصمة لوحدها، فعطل تاني
        #  مختلف بيوصل فورًا.
        with quiet('إنذار خطأ الواجهة'):
            import alerting
            _d = json.loads(body) if body.strip().startswith('{') else {}
            _msg = str(_d.get('message') or '')[:200]
            # ⚠️ **فشل تحميل ملف موجود = نت الموظف، مش عطل في النظام.**
            #
            # حصل يوم ١٠ سبتمبر ٢٠٢٦: إنذار «SCRIPT فشل تحميل
            # 05-ai-report.js». اتفحص على طول:
            #
            #   • الملف موجود وبيرجّع 200 والنسخة مطابقة
            #   • صفر طلب فاشل عليه في لوج السيرفر
            #   • الإنذار جه بعد آخر نشر بـ٣٦ دقيقة (مش وقت نشر)
            #   • خطأ واحد بس في ١٢ ساعة
            #
            # يعني الطلب **ماوصلش السيرفر أصلاً** — اتصال الموظف قطع.
            #
            # ولو سبنا ده بيبعت، القناة بتبقى ضجيج: كل موظف نته
            # بيقطع بيولّد إنذار، والواحد بيكتم القناة — فالعطل
            # الحقيقي مايوصلش. وده بالظبط اللي اتبنت القناة عشان
            # تتجنّبه.
            #
            # **بس الفحص مش إسكات:** لو الملف **مش موجود** على
            # السيرفر، ده نشر مكسور — نفس عيلة عطل ٨ سبتمبر
            # بالظبط — والإنذار بيتبعت أقوى.
            # ⚠️ الشرط بيشوف `kind` **قبل** النص.
            #
            # أول نسخة كانت بتشوف النص العربي بس (`'فشل تحميل' in _msg`).
            # وأول تجربة كشفت المشكلة: الرسالة وصلت السيرفر
            # «??? ????? SCRIPT» — الترميز اتكسر في الطريق، فالشرط
            # مامطبقش والإنذار اتبعت.
            #
            # `error-reporter.js` بيبعت `kind: 'resource'` لكل فشل
            # تحميل مورد، وده معرّف برمجي مابيتكسرش في الترميز ولا
            # بيتغيّر لو صياغة الرسالة اتعدّلت. النص فضل كخط تاني
            # للنسخ القديمة اللي لسه شغّالة في متصفحات مفتوحة.
            _skip, _extra = False, ''
            if _d.get('kind') == 'resource' or 'فشل تحميل' in _msg:
                _p = str(_d.get('source') or '')
                _rel = _p.split('/static/', 1)[-1].split('?')[0] if '/static/' in _p else ''
                # ⚠️ **ملف من سيرفر تاني (خطوط جوجل، CDN) = مش عطل عندنا.**
                # ١٦ سبتمبر: إنذار «فشل تحميل LINK css2?family=Inter…Cairo» من
                # آيفون. ده ملف خطوط جوجل؛ الصفحة بتكمل بالخط البديل. نت
                # العميل أو مانع إعلانات — مفيش حاجة نصلّحها عندنا، فبيتسجّل بس.
                # (مورد مفقود من عندنا لسه بينذر تحت — ده نشر ناقص.)
                from urllib.parse import urlparse
                _host = (urlparse(_p).hostname or '').lower()
                if _host and _host not in (request.host.split(':')[0].lower(),
                                           'al-saeb-crm.online', 'www.al-saeb-crm.online'):
                    logger.info('فشل تحميل مورد خارجي (%s) — مش إنذار%s', _host, _who)
                    _skip = True
                    _rel = ''
                if _rel:
                    _full = os.path.join(app.static_folder, *_rel.split('/'))
                    if os.path.isfile(_full):
                        # الملف سليم — العطل عند العميل
                        logger.info(
                            'فشل تحميل مورد موجود (%s) — اتصال المستخدم، '
                            'مش إنذار%s', _rel, _who)
                        _skip = True
                    else:
                        _extra = '  ⚠️ الملف **مش موجود على السيرفر** — نشر ناقص'

            # زواحف البحث (bingbot/Googlebot) بتفتح الصفحات ومابتشغّلش كل
            # السكربتات — فبتطلّع «$ is not defined». اتبعت إنذار «الواجهة
            # وقعت عند موظف» من bingbot يوم ١٢ سبتمبر. بيتسجّل بس.
            _ua = (str(_d.get('ua') or '') + ' ' + request.headers.get('User-Agent', '')).lower()
            if any(b in _ua for b in ('bot/', 'bot.htm', 'crawler', 'spider', 'googlebot',
                                      'bingbot', 'headlesschrome', 'lighthouse')):
                _skip = True

            # نتيجة مش سبب: ملف أساسي فشل قبلها والمتصفح عارف (error-reporter.js
            # بيعلّمها). السبب بيوصل لوحده كبلاغ `page-dead` واحد.
            if _d.get('cascade'):
                _skip = True

            if _msg and not _skip:
                _sig = re.sub(r'\d+', 'N', _msg)[:120]
                _src = str(_d.get('source') or '').split('/')[-1][:60]
                alerting.send(
                    'الصفحة وقفت عند موظف — حدّثها مرتين ومانفعتش'
                    if _d.get('kind') == 'page-dead' else 'الواجهة وقعت عند موظف',
                    '{}  |  {}:{}  |  الصفحة: {}{}{}'.format(
                        _msg, _src, _d.get('line') or '?',
                        str(_d.get('page') or '?')[:60], _who, _extra),
                    key='clienterr:' + _sig + _src)
    except Exception:
        logger.debug('عطل مكتوم في app.py:8845', exc_info=True)
    return ('', 204)

# ==================== [إضافة] تحويل الليدز + إشعارات نشاط الموظفين للأدمن ====================
# (اتضافت في آخر الملف — بتتسجّل تحت gunicorn زي _client_error_log)

@app.route('/api/leads/<lead_id>/transfer', methods=['POST'])
@require_auth
def transfer_lead_secure(lead_id):
    """تحويل ليد لموظف آخر. الموظف يحوّل ليدزه فقط؛ الأدمن/المانيجر أي ليد."""
    try:
        body = request.get_json() or {}
        to_agent = str(body.get('employee_id') or body.get('to_agent_id') or body.get('assigned_to') or '').strip()
        if not to_agent:
            return error_response('اختر الموظف المستلم', 400)
        cur = db.table('leads').select('assigned_to, name, phone').eq('id', lead_id).single().execute()
        if not cur.data:
            return error_response('الليد غير موجود', 404)
        role = (db.table('employees').select('role').eq('id', request.user_id).single().execute().data or {}).get('role')
        if role not in ('admin', 'manager', 'owner') and cur.data.get('assigned_to') != request.user_id:
            return error_response('مش مسموح — الليد ده مش مسند ليك', 403)
        tgt = db.table('employees').select('id, full_name').eq('id', to_agent).single().execute()
        if not tgt.data:
            return error_response('الموظف المستلم غير موجود', 404)
        db.table('leads').update({'assigned_to': to_agent}).eq('id', lead_id).execute()
        with quiet():
            _me = db.table('employees').select('full_name').eq('id', request.user_id).single().execute()
            _frm = (_me.data or {}).get('full_name') or 'موظف'
            db.table('actions_log').insert({
                'employee_id': request.user_id, 'lead_id': lead_id, 'action': 'lead_transferred',
                'xp_earned': 0, 'coins_earned': 0,
                'details': {'to': tgt.data.get('full_name'), 'to_id': to_agent,
                            'summary': '↪️ {} حوّل الليد لـ {}'.format(_frm, tgt.data.get('full_name'))},
                'ref_type': 'lead_transfer',
            }).execute()
        with quiet():
            notify_lead_assigned(to_agent, cur.data.get('name'), cur.data.get('phone'), lead_id)
        return success_response({'lead_id': lead_id, 'assigned_to': to_agent}, 'تم تحويل الليد ✅')
    except Exception as e:
        return error_response('خطأ في التحويل: ' + str(e), 500)


# ---- إشعارات: أي أكشن يعمله موظف (مش أدمن) يوصل لكل الأدمنز ----
import queue as _queue_notify
import threading as _th_notify
import time as _time_notify

_admin_ids_cache = {'ids': [], 'exp': 0.0}
_admin_ids_lock = _th_notify.Lock()

def _notify_admin_ids():
    now = _time_notify.time()
    with _admin_ids_lock:
        if _admin_ids_cache['exp'] > now:
            return _admin_ids_cache['ids']
    try:
        r = db.table('employees').select('id').eq('role', 'admin').eq('is_active', True).execute()
        ids = [x['id'] for x in (r.data or [])]
    except Exception:
        ids = []
    with _admin_ids_lock:
        _admin_ids_cache['ids'] = ids
        _admin_ids_cache['exp'] = now + 300
    return ids

# ⚠️ الكاش ده كان **بلا قفل وبلا سقف**.
#
#   • بلا قفل: بينكتب من كل خيوط جونيكورن (٣٢ خيط) — وهو الوحيد
#     كده، كل الكاشات التانية في `core.py` متقفّلة.
#   • بلا سقف: مفتاح لكل مستخدم بيفضل للأبد. مش تسريب كبير في
#     فريق مبيعات، بس نفس الشكل بالظبط في `_admin_push_throttle`
#     و`_last_seen_throttle` — تلات قواميس بتكبر ومحدش بينضّفها.
#
# التنضيف بسيط: لما يتعدّى السقف، نشيل المنتهي. لو كلهم لسه صالحين
# (حالة نادرة) نفضّي الكاش كله — إعادة بناء أرخص من نمو بلا حد.
_act_role_cache = {}
_act_role_lock = _th_notify.Lock()
_ACT_ROLE_MAX = 2000


def _gc_ttl_cache(cache, lock, max_size, now):
    """ينضّف قاموس {key: (value, expires_at)} لما يتعدّى السقف."""
    with lock:
        if len(cache) <= max_size:
            return
        for k, v in list(cache.items()):
            if v[1] < now:
                cache.pop(k, None)
        if len(cache) > max_size:
            cache.clear()


def _notify_actor(uid):
    now = _time_notify.time()
    with _act_role_lock:
        e = _act_role_cache.get(uid)
    if e and e[1] > now:
        return e[0]
    try:
        r = db.table('employees').select('role, full_name').eq('id', uid).single().execute()
        role = (r.data or {}).get('role')
        nm = (r.data or {}).get('full_name') or 'موظف'
    except Exception:
        role, nm = None, 'موظف'
    with _act_role_lock:
        _act_role_cache[uid] = ((role, nm), now + 120)
    _gc_ttl_cache(_act_role_cache, _act_role_lock, _ACT_ROLE_MAX, now)
    return (role, nm)

_ACT_LABELS = [
    (re.compile(r'/api/leads/[^/]+/transfer'), 'حوّل ليد لموظف'),
    (re.compile(r'/api/leads/[^/]+/status'), 'غيّر حالة ليد'),
    (re.compile(r'/api/leads/[^/]+/note'), 'أضاف ملاحظة على ليد'),
    (re.compile(r'/api/leads/[^/]+/assign'), 'أعاد تعيين ليد'),
    (re.compile(r'/api/leads/[^/]+/call'), 'سجّل مكالمة'),
    (re.compile(r'/api/leads/[^/]+/whatsapp'), 'بعت واتساب'),
    (re.compile(r'/api/leads/[^/]+/message'), 'بعت رسالة'),
    (re.compile(r'/api/leads/[^/]+/followup'), 'حدّد متابعة لليد'),
    (re.compile(r'/api/leads/[^/]+$'), 'عدّل بيانات ليد'),
    (re.compile(r'/api/leads$'), 'أضاف ليد جديد'),
    (re.compile(r'/api/deals'), 'سجّل صفقة'),
    (re.compile(r'/api/owners'), 'عدّل بيانات مالك'),
    (re.compile(r'/api/listings'), 'عدّل عقار'),
    (re.compile(r'/api/transactions'), 'عدّل معاملة'),
    (re.compile(r'/api/tasks'), 'حدّث مهمة'),
    (re.compile(r'/api/documents'), 'رفع مستند'),
]

def _notify_label(path, method):
    for rx, lbl in _ACT_LABELS:
        if rx.search(path):
            return lbl
    verb = {'POST': 'أضاف', 'PATCH': 'عدّل', 'PUT': 'عدّل', 'DELETE': 'حذف'}.get(method, 'نفّذ إجراء')
    return verb + ' (' + path.replace('/api/', '') + ')'

_ACT_DENY = re.compile(r'/(lock|unlock|position|presence|heartbeat|keepalive|notifications|high[-_]?five|stamina|typing|ping|seen|read|_clientlog)\b')
_admin_push_throttle = {}
_ADMIN_PUSH_MIN_GAP = 10

def _notify_admins_action(uid, actor, method, path):
    try:
        admins = [a for a in _notify_admin_ids() if a != uid]
        if not admins:
            return
        msg = actor + ': ' + _notify_label(path, method)
        rows = [{'employee_id': a, 'event_type': 'employee_action', 'title': 'نشاط موظف',
                 'message': msg, 'icon': '🔔', 'is_public': False,
                 'metadata': {'path': path, 'method': method, 'actor_id': uid}} for a in admins]
        with quiet():
            db.table('activity_feed').insert(rows).execute()
        now = _time_notify.time()
        for a in admins:
            if now - _admin_push_throttle.get(a, 0) >= _ADMIN_PUSH_MIN_GAP:
                _admin_push_throttle[a] = now
                with quiet():
                    send_push_to_employee(a, '🔔 نشاط موظف', msg, '/admin')
        # سقف: عدد الأدمنز محدود، بس القاموس ده مالوش أي تنضيف
        # وبيفضل عايش طول عمر العملية.
        if len(_admin_push_throttle) > 500:
            cutoff = now - _ADMIN_PUSH_MIN_GAP
            for k in [k for k, v in list(_admin_push_throttle.items())
                      if v < cutoff]:
                _admin_push_throttle.pop(k, None)
    except Exception:
        logger.debug('عطل مكتوم في app.py:8973', exc_info=True)


# ─── طابور الإشعارات ───
# ⚠️ كان `Thread(...).start()` على **كل** طلب POST/PATCH/DELETE.
# مفيش pool ولا سقف: ١٠٠ طلب في الثانية = ١٠٠ ثريد جديد، كل واحد
# بيفتح اتصال للداتابيز وبيبعت push. الثريدات دي بتزاحم الـ٣٢ ثريد
# بتوع جونيكورن على نفس الـGIL ونفس الشبكة، فالطلبات الحقيقية بتبطّأ
# بسبب شغل خلفي مالوش أولوية أصلاً.
#
# دلوقتي: طابور محدود بـ٥٠٠ + عامل واحد ثابت. الطابور لو اتملى،
# بنرمي الأقدم **بصوت** — إشعار «نشاط موظف» ضايع أهون من طلب
# مستخدم بيستنى.
_notify_q = _queue_notify.Queue(maxsize=500)


def _notify_worker():
    while True:
        item = _notify_q.get()
        try:
            _notify_admins_action(*item)
        except Exception:
            logger.debug('عطل مكتوم في عامل الإشعارات', exc_info=True)
        finally:
            _notify_q.task_done()


_th_notify.Thread(target=_notify_worker, daemon=True,
                  name='admin-notify').start()


def _queue_notify_action(uid, actor, method, path):
    try:
        _notify_q.put_nowait((uid, actor, method, path))
    except _queue_notify.Full:
        logger.warning('طابور إشعارات الأدمن اتملى — اترمى إشعار %s %s',
                       method, path)


# ==================== سجل النشاط ====================
#
# ⚠️ ليه اتعمل: حسين سأل «عمر دخل عمل إيه بالظبط؟» ومكانش فيه
# إجابة. اللي طلعناه كان ٧ صفوف من `rate_limit_log` — دخل دقيقة
# و١١ ثانية وفتح شاشة الليدز ٣ مرات. أي حاجة تانية عملها كانت
# هتضيع، لأن مفيش تتبّع طلبات لكل موظف في النظام.
#
# ─── ثلاث قرارات في التصميم ───
#
# ١. **الكتابة في خيط منفصل.** الهوك ده بيشتغل على كل طلب موثّق.
#    كتابة متزامنة في القاعدة معناها إن كل نداء في النظام بيستنى
#    كتابة زيادة — يعني بطّأنا الفريق كله عشان نراقبه.
#
# ٢. **`_ACT_DENY` بيستثني الاستطلاع المتكرر** (إشعارات، presence،
#    heartbeat). من غيره ٧٠٪ من الصفوف بتبقى «التطبيق بيسأل هل فيه
#    جديد» — ضجيج بيغرق النشاط الحقيقي ويضخّم الجدول.
#
# ٣. **فشل التسجيل مايوقّعش الطلب.** سجل مراقبة بيكسّر الشغل اللي
#    بيراقبه = عطل أسوأ من اللي بيحله.

def _owner_ids():
    """أصحاب النظام — دول اللي بيستقبلوا إشعارات النشاط."""
    with quiet('جلب المالكين'):
        r = db.table('employees').select('id').eq('role', 'owner').eq(
            'is_active', True).execute()
        return [e['id'] for e in (r.data or [])]
    return []


def _log_activity(uid, method, path, status, duration_ms, ip, ua):
    with quiet('تسجيل النشاط', level='debug'):
        db.table('activity_log').insert({
            'employee_id': uid, 'method': method, 'path': path,
            'status': status, 'duration_ms': duration_ms,
            'ip_address': ip, 'user_agent': (ua or '')[:200],
        }).execute()

    # ─── فتح/تمديد الجلسة ───
    #
    # ⚠️ نداء واحد للقاعدة مش تلاتة: الدالة دي بتشتغل مع كل طلب
    # موثّق، فقراءة-ثم-كتابة من هنا كانت هتخلّي كل نداء في النظام
    # ٣ رحلات بدل واحدة.
    with quiet('تحديث الجلسة', level='debug'):
        r = db.rpc('touch_work_session', {'p_employee': uid}).execute()
        is_new = r.data if isinstance(r.data, bool) else bool(r.data)
        if not is_new:
            return

        # جلسة جديدة → «دخل النظام»
        #
        # ⚠️ المالك مستثنى من إشعارات نفسه. من غير ده، كل مرة تفتح
        # النظام بيوصلك إشعار إنك فتحت النظام.
        owners = _owner_ids()
        if uid in owners:
            return
        emp = db.table('employees').select('full_name, email').eq(
            'id', uid).single().execute()
        name = (emp.data or {}).get('full_name') or (emp.data or {}).get('email') or 'موظف'
        for oid in owners:
            send_push_to_employee(
                oid, '🔵 دخول للنظام', f'{name} فتح النظام دلوقتي',
                url='/admin#activity')


@app.before_request
def _activity_start():
    request._t0 = time.time()


@app.after_request
def _activity_record(response):
    try:
        # ⚠️ متسجّلش في الاختبارات. المسجّل بيكتب على **كل** طلب
        # موثّق، وفي الاختبارات بيشارك نفس عميل القاعدة الوهمي —
        # فكل اختبار بيعدّ عمليات الكتابة بيلاقي صف زيادة ويقع.
        # (حصل فعلاً: `test_push_subscribe_web` و`_native`.)
        # السلوك نفسه متغطّى باختبارات على المصدر في
        # `test_activity_log.py`.
        if app.config.get('TESTING'):
            return response
        uid = getattr(request, 'user_id', None)
        if not uid:
            return response                     # مش موثّق — مفيش صاحب للحركة
        path = request.path
        if not path.startswith('/api/') or _ACT_DENY.search(path):
            return response
        dur = int((time.time() - getattr(request, '_t0', time.time())) * 1000)
        threading.Thread(
            target=_log_activity,
            args=(uid, request.method, path[:300], response.status_code,
                  dur, _client_ip(), request.headers.get('User-Agent')),
            daemon=True).start()
    except Exception:
        logger.debug('عطل مكتوم في تسجيل النشاط', exc_info=True)
    return response


# ⚠️ **متضيفش `lang=ar` — الخدمة مابتدعمهاش وبتتجاهلها بصمت.**
# اللغات المتاحة: en, de, es, fr, ja, pt-BR, ru, zh. جرّبتها ورجعت
# إنجليزي زي ما هي، من غير أي خطأ يقول ليه. فأسماء المدن هتفضل
# إنجليزي جوّه الجدول العربي، وده مقبول أكتر من ترجمة بجدول عندنا
# بتبوظ على أول اسم مش في القايمة.
_GEO_URL = 'http://ip-api.com/json/{ip}?fields=status,country,regionName,city,lat,lon,isp'
_PRIVATE_IP = re.compile(r'^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|::1$)')


def _resolve_ip(ip: str) -> dict:
    """
    موقع تقريبي لعنوان IP، بكاش دائم.

    ⚠️ الدقة **مدينة** مش عنوان — الخدمة بترجّع مكان مزوّد الخدمة.
    مع بيانات الموبايل ممكن تقول إمارة تانية خالص. أي حد بيقرا
    النتيجة لازم يشوف `location_source = ip` جنبها.

    ⚠️ الكاش دائم مش مؤقّت: الـIP الواحد موقعه مابيتغيّرش، وفتح
    الشاشة بيسأل عن ٢٠٠ صف — من غير كاش دي ٢٠٠ نداء خارجي في
    الثانية، والخدمة المجانية بتحظر بعد ٤٥ في الدقيقة.
    """
    if not ip or _PRIVATE_IP.match(ip):
        return {}
    with quiet('كاش موقع IP'):
        c = db.table('ip_geo_cache').select('*').eq('ip', ip).limit(1).execute()
        if c.data:
            row = c.data[0]
            return {} if row.get('failed') else row

    out, failed = {}, True
    try:
        import urllib.request as _u
        with _u.urlopen(_GEO_URL.format(ip=ip), timeout=4) as r:
            j = json.loads(r.read().decode('utf-8'))
        if j.get('status') == 'success':
            out = {'city': j.get('city'), 'region': j.get('regionName'),
                   'country': j.get('country'), 'latitude': j.get('lat'),
                   'longitude': j.get('lon'), 'isp': j.get('isp')}
            failed = False
    except Exception as e:
        logger.debug('فشل تحديد موقع %s: %s', ip, e)

    # ⚠️ الفشل بيتخزّن برضه — من غيره الـIP اللي الخدمة مش عارفاه
    # بيتساءل عنه في كل فتحة للشاشة للأبد.
    with quiet('حفظ كاش الموقع'):
        db.table('ip_geo_cache').insert({'ip': ip, 'failed': failed, **out}).execute()
    return out


@app.route('/api/me/location', methods=['POST'])
@require_auth
def report_device_location():
    """
    بيستقبل إحداثيات GPS من الجهاز ويحطها على آخر حركة للمستخدم.

    ⚠️ ليه مسار منفصل ومش مع كل طلب: الموقع بيتاخد من المتصفح
    بعملية غير متزامنة بتاخد ثواني. ربطه بالطلبات كان هيأخّرها كلها.
    الواجهة بتبعته مرة واحدة عند فتح الصفحة.

    ⚠️ وبيتبعت **بس** لو الإذن ممنوح خلاص — الواجهة مابتسألش من
    جديد (شوف `sendDeviceLocation` في app-admin.js). ده مقصود:
    السؤال المتكرر بيتقفل من المستخدم بـ«رفض دائم» وساعتها بنخسر
    حتى تسجيل الحضور.
    """
    try:
        b = request.get_json(silent=True) or {}
        lat, lon = b.get('latitude'), b.get('longitude')
        if lat is None or lon is None:
            return error_response('إحداثيات ناقصة', 400)
        db.table('activity_log').update({
            'latitude': float(lat), 'longitude': float(lon),
            'accuracy_m': int(b.get('accuracy') or 0) or None,
            'location_source': 'gps',
        }).eq('employee_id', request.user_id).gte(
            'created_at', (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        ).execute()
        return success_response({'ok': True})
    except Exception as e:
        return error_response(f'Location error: {e}', 500)


@app.route('/api/activity/sessions/sweep', methods=['POST'])
def sweep_finished_sessions():
    """
    بيبعت ملخّص «خرج» للجلسات اللي سكتت.

    ⚠️ ليه كرون مش لحظي: الويب **مافيهوش خروج**. مفيش أي إشارة من
    المتصفح إن المستخدم قفل الصفحة أو مشي. الطريقة الوحيدة إننا
    نستنى سكوت ٣٠ دقيقة ونعتبرها انتهت.

    محمي بـ`CRON_SECRET` زي باقي مهام الكرون، ومعفى من الـCSRF
    (بيتنادى من `alsaeb-cron.sh` بهيدر مش بتوكن).
    """
    if request.headers.get('X-Cron-Secret') != os.getenv('CRON_SECRET', ''):
        return error_response('غير مصرّح', 403)
    try:
        owners = _owner_ids()
        if not owners:
            return success_response({'sent': 0, 'reason': 'مفيش مالك'})

        rows = (db.rpc('pending_session_summaries', {'p_gap_min': 30})
                .execute().data or [])
        sent = 0
        for s in rows:
            mins = s.get('minutes') or 0
            reqs = s.get('requests') or 0
            work = s.get('real_work') or 0
            name = s.get('employee_name') or 'موظف'

            # ⚠️ التمييز ده هو المفيد فعلاً: الفرق بين «دخل واشتغل»
            # و«دخل وخرج». من غيره الإشعار بيقول رقم من غير معنى.
            tail = (f'{work} فعل مسجّل' if work
                    else '⚠️ مسجّلش أي مكالمة ولا واتساب')
            body = f'قعد {mins} دقيقة · {reqs} طلب · {tail}'

            for oid in owners:
                send_push_to_employee(oid, f'⚪ {name} خرج', body,
                                      url='/admin#activity')
            with quiet('تعليم الجلسة'):
                db.rpc('mark_session_notified',
                       {'p_session': s['session_id']}).execute()
            sent += 1
        return success_response({'sent': sent})
    except Exception as e:
        return error_response(f'Sweep error: {e}', 500)


@app.route('/api/admin/activity/overview', methods=['GET'])
@check_role(['owner'])
def get_activity_overview():
    """ملخّص كل موظف — الصفحة الرئيسية للسجل."""
    try:
        days = max(1, min(90, int(request.args.get('days', 7))))
        r = db.rpc('employee_activity_overview', {'p_days': days}).execute()
        return success_response({'employees': r.data or [], 'days': days})
    except Exception as e:
        return error_response(f'Overview error: {e}', 500)


@app.route('/api/admin/activity', methods=['GET'])
@check_role(['owner'])
@paginated(default=50, max_size=200)
def get_activity_log():
    """
    سجل النشاط الخام.

    ⚠️ `@check_role(['owner'])` مش `['admin','owner']` — ده مقصود.
    حسين طلبه «يظهر لحسابي أنا بس». الأدمن بيشوف بيانات العملاء،
    لكن **مين بيراقب مين** قرار مالك النظام لوحده.
    """
    try:
        q = db.table('activity_log').select(
            'employee_id, method, path, status, duration_ms, ip_address, '
            'latitude, longitude, accuracy_m, location_source, created_at',
            count='exact')
        emp = request.args.get('employee_id')
        if emp:
            q = q.eq('employee_id', emp)
        since = request.args.get('since')
        if since:
            q = q.gte('created_at', since)
        r = q.order('created_at', desc=True).range(*request.page_range).execute()

        # اسم الموظف بدل الرقم — الرقم مالوش معنى للي بيقرا
        names = {}
        with quiet('جلب أسماء الموظفين'):
            ids = list({row['employee_id'] for row in (r.data or []) if row.get('employee_id')})
            if ids:
                res = db.table('employees').select('id, full_name, email').in_('id', ids).execute()
                names = {e['id']: (e.get('full_name') or e.get('email')) for e in (res.data or [])}
        # موقع الـIP — تقريبي (مدينة)، وبيتحل بس للصفوف اللي مفيهاش GPS
        #
        # ⚠️ بنجمع الـIPs المختلفة الأول ونحلّها مرة واحدة لكل واحد.
        # صفحة فيها ٢٠٠ صف عادةً فيها ٢–٣ IPs بس — من غير التجميع
        # ده كنا هنعمل ٢٠٠ نداء بدل ٣.
        geo = {}
        for ip in {row.get('ip_address') for row in (r.data or []) if row.get('ip_address')}:
            geo[ip] = _resolve_ip(ip)

        for row in (r.data or []):
            row['employee_name'] = names.get(row.get('employee_id'))
            if row.get('location_source') != 'gps':
                g = geo.get(row.get('ip_address')) or {}
                if g:
                    row['geo_city'] = g.get('city')
                    row['geo_country'] = g.get('country')
                    row['geo_isp'] = g.get('isp')
                    row['location_source'] = 'ip'

        return success_response({
            'items': r.data, 'total': getattr(r, 'count', None),
            'page': request.page, 'per_page': request.per_page,
        })
    except Exception as e:
        return error_response(f'Activity log error: {e}', 500)


@app.route('/api/admin/activity/sessions/<employee_id>', methods=['GET'])
@check_role(['owner'])
def get_activity_sessions(employee_id):
    """
    جلسات الموظف — «دخل امتى وقعد قد إيه».

    ⚠️ المدة **نشاط** مش وقت فتح المتصفح: الويب مافيهوش «خروج»،
    فالجلسة معرّفة بفجوة أقل من ٣٠ دقيقة بين الطلبات. لو الموظف
    ساب الشاشة مفتوحة من غير ما يعمل حاجة، مش هيتحسب — وده الصح،
    الرقم اللي يهم هو الشغل مش الجلوس.
    """
    try:
        days = max(1, min(90, int(request.args.get('days', 7))))
        r = db.rpc('employee_sessions', {
            'p_employee': employee_id, 'p_days': days, 'p_gap_min': 30,
        }).execute()
        return success_response({'sessions': r.data or [], 'days': days})
    except Exception as e:
        return error_response(f'Sessions error: {e}', 500)


@app.after_request
def _admin_action_notify(response):
    try:
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return response
        uid = getattr(request, 'user_id', None)
        if not uid or response.status_code >= 400:
            return response
        path = request.path
        if not path.startswith('/api/') or _ACT_DENY.search(path):
            return response
        role, actor = _notify_actor(uid)
        # ⚠️ كان `role == 'admin'` بس. الـ`owner` أعلى من الأدمن
        # (`ROLE_ALIASES` في core.py بتوّرثه كل صلاحياته) — بس هنا
        # ماكانش مستثنى، فكل حركة يعملها الأونر كانت بتولّد إشعار
        # لكل أدمن في الشركة. صاحب النظام كان بيقصف فريقه بإشعارات
        # عن نفسه.
        if role in ('admin', 'owner'):
            return response
        _queue_notify_action(uid, actor, request.method, path)
    except Exception:
        logger.debug('عطل مكتوم في app.py:8991', exc_info=True)
    return response


# ==================== RUN (DEV ONLY) ====================
#
# ⚠️ البلوك ده لازم يفضل **آخر حاجة في الملف**، من غير أي كود بعده.
#
# `app.run()` بيحجز التنفيذ لحد ما السيرفر يقف. أي `@app.route` أو
# `@app.after_request` مكتوب تحته **مابيتسجّلش خالص** لما تشغّل
# `python app.py` — الاستيراد بيقف عنده ومابيكمّلش.
#
# وده كان حاصل فعلاً: كان فيه ٢٠٢ سطر بعد البلوك ده، فيهم مسار
# `/api/leads/<id>/transfer` و`/api/_clientlog` وهوك الإشعارات
# `_admin_action_notify` وعامل الطابور. تحت جونيكورن كلهم شغالين
# (جونيكورن بيستورد الملف كله وماينفّذش البلوك ده أصلاً)، وفي
# التطوير مش موجودين. يعني كنت بتختبر محلياً نظام **مختلف** عن
# اللي على السيرفر: مسار بيرجّع 404 عندك وشغال عندهم.
#
# القاعدة: لو هتضيف مسار جديد، ضيفه **فوق** الفاصل ده.

if __name__ == '__main__':
    # ⚠️ كان هنا مسار تاني بنفس القاعدة بتاعة `serve_uploaded_file`
    # (سطر ~12088) بيقدّم أي ملف من مخزن الرفع **من غير أي تحقق من
    # التوقيع**. اتشال.
    #
    # ماكانش بيشتغل — فلاسك بيرجّح المسار المسجّل الأول، واللي هو
    # النسخة المحمية — فمكانش فيه ثغرة مفتوحة. بس ده اعتماد على
    # ترتيب التسجيل، مش على تحقق. أي إعادة ترتيب كانت هتحوّله
    # لتسريب صامت لكل المستندات المحمية، ومحدش هياخد باله لأن
    # الاتنين شكلهم بيشتغل.
    #
    # التطوير كان كده بيشغّل كود **مختلف** عن السيرفر — بالظبط
    # الحاجة اللي الفاصل اللي فوق ده بيحذّر منها.
    import os as _os
    _port = int(_os.getenv('PORT', '5000'))
    _debug = _os.getenv('FLASK_DEBUG', '0') in ('1', 'true', 'True')
    app.run(host='0.0.0.0', port=_port, debug=_debug)
# end of app.py

