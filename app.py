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
import time
import json
import logging
import os
import queue
import re
import threading
from datetime import datetime, timedelta

from flask import (
    Flask,
    g,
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

from company_identity import legacy_installation, public_origin

ALLOWED_ORIGINS = ([
    'https://al-saeb-crm.online',
    'https://www.al-saeb-crm.online',
] if legacy_installation() else [public_origin()]) + [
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

# ⚠️ `_env_num` بقى في `core.py` (بتتستخدم في ١٣ مكان وفي أكتر من
# وحدة). الاستيراد هنا بدري عن كتلة `from core import (...)` اللي
# تحت، لأن السطور دي بتتنفّذ وقت التحميل مش جوّه دالة.
from core import (_env_num, geocode_location, _is_admin_user,  # noqa: E402,F401
                  LEAD_OPEN_CAP, LEAD_TERMINAL_STATUSES, _open_leads_count)

# ==================== SMTP Email Config ====================
SMTP_HOST = os.getenv('SMTP_HOST', '')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
SMTP_USER = os.getenv('SMTP_USER', '')
SMTP_PASS = os.getenv('SMTP_PASS', '')
SMTP_FROM = os.getenv('SMTP_FROM', SMTP_USER)


# ─── محدّد معدّل بالـ IP للمسارات العامة (اللي مفيهاش تسجيل دخول) ───



# ==================== CSRF Protection ====================
# Require X-Requested-With header on state-changing requests (POST/PUT/PATCH/DELETE)
# Browsers block cross-origin custom headers without CORS preflight approval
CSRF_SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}
CSRF_EXEMPT_PATHS = {'/api/_clientlog', '/api/webhooks/whatsapp', '/webhook/facebook', '/webhook/lead/',
                     '/api/billing/webhooks/stripe', '/api/billing/webhooks/tap',
                     '/api/health', '/api/wa/gateway/',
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
                     '/api/chat/purge', '/api/bot/portal-leads/run'}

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
        # الاتنين: توكن القاعدة **وسياق التطبيق** — الأخير كان بيفضل على الخيط
        from core import clear_tenant
        clear_tenant()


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


# Store reviewers authenticate normally but never reach CRM customer handlers.
from mobile_review import bp as mobile_review_bp, guard as mobile_review_guard
app.register_blueprint(mobile_review_bp)
app.before_request(mobile_review_guard)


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
# ⚠️ الختم لازم يتحط في الصفحة نفسها عشان الطرفين يقارنوا **نفس
# الرقم**. لو الواجهة قرأت رقمها من مصدر والسيرفر من مصدر تاني،
# الاتنين مابيتساووش أبدًا والشريط بيفضل يقول «فيه تحديث» للأبد.
# (ده حصل فعلاً — شوف `_build_stamp`.)
app.jinja_env.globals['build_stamp'] = lambda: _build_stamp()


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
    # مختصر عن قصد: المسار عام ومحتاجش يعرّف نسخة ولا مسارات (تقرير المراجعة ٥ أكتوبر)
    return jsonify({'status': 'online'})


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
# ⚠️ **الختم ده كان مبني على ملف واحد — وده كان بيعطّل الغرض كله.**
#
# كان: `asset('/static/js/app/01-config-supabase.js')`.
#
# اتقاس على الإنتاج (٢٣ سبتمبر ٢٠٢٦): نشرنا تلات إصلاحات في
# `04-workflow-approvals.js` و`05-ai-report.js` و
# `06-accounts-integrations.js`. الملفات دي اتحدّثت فعلاً وأي حد
# يعمل ريفريش بياخدها — بس `01-config-supabase.js` **ماتغيّرش**،
# فالختم فضل زي ما هو، وكل تبويب مفتوح فضل يقول «انت على أحدث
# نسخة» وهو شغّال على الكود القديم.
#
# ودي بالظبط الحالة المكتوبة فوق: المندوب بيسيب التبويب مفتوح
# اليوم كله. يعني الحارس كان بيفشل في نفس السيناريو اللي اتعمل
# عشانه — وبيفشل **في صمت**، بيقول «كله تمام».
#
# دلوقتي: أحدث وقت تعديل في كل أجزاء الواجهة. أي ملف يتغيّر،
# الختم يتغيّر.
#
# ⚠️⚠️ **وغلطة اتعملت هنا ولازم تفضل مكتوبة.**
#
# أول نسخة من الإصلاح غيّرت السيرفر بس. الواجهة كانت لسه بتقرا
# رقمها من `?v=` بتاع `01-config-supabase.js`، فالرقمين بقوا من
# **مصدرين مختلفين** ومستحيل يتساووا — وشريط «فيه نسخة جديدة»
# فضل يطلع كل ٥ دقايق ومع كل رجوع للتبويب، حتى بعد التحديث.
#
# والتعليق اللي كان مكتوب في المكان ده قبل التعديل كان بيحذّر من
# ده بالحرف. مسحته وأنا بعدّل، والعطل حصل بعدها بدقايق.
#
# الحل: الختم بيتحط في `<html data-build>` من نفس الدالة دي،
# والواجهة بتقراه من هناك. مصدر واحد للطرفين.
#
# بيتحسب **مرة واحدة** لكل عملية زي `asset()` — النشر بيعمل
# `docker compose up -d --build app` يعني بيعيد تشغيل العملية،
# فالكاش بيتصفّر لوحده مع كل نشر.
_BUILD_STAMP = None


def _build_stamp():
    global _BUILD_STAMP
    if _BUILD_STAMP:
        return _BUILD_STAMP
    if _RELEASE_TAG:
        _BUILD_STAMP = _RELEASE_TAG
        return _BUILD_STAMP
    import glob as _glob
    root = os.path.dirname(os.path.abspath(__file__))
    newest = 0
    with quiet('حساب ختم النسخة', level='debug'):
        for pat in ('static/js/app/*.js', 'static/js/*.js',
                    'static/css/*.css', 'templates/admin.html'):
            for f in _glob.glob(os.path.join(root, pat)):
                m = int(os.path.getmtime(f))
                if m > newest:
                    newest = m
    # الصفر معناه إن القراءة فشلت — نرجّع للمصدر القديم بدل ما
    # نقول «مفيش نسخة» ونكسر المقارنة في المتصفح.
    _BUILD_STAMP = str(newest) if newest else         asset('/static/js/app/01-config-supabase.js').split('?v=')[-1]
    return _BUILD_STAMP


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
    return jsonify({'build': _build_stamp(), 'force_at': force_at})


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
    # اسم العلامة white-label: كل نسخة شركة بتعرض اسمها (COMPANY_NAME).
    # الافتراضي "AL SAEB" عشان الإنتاج القائم ما يتغيّرش.
    brand = os.getenv('COMPANY_NAME') or 'AL SAEB'
    return render_template('admin.html', brand=brand)


@app.route('/notifications')
def notifications_redirect():
    return redirect('/app/notifications', code=302)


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


@app.route('/api/config')
def public_config():
    """
    Public config لاستخدام الـ client-side Supabase SDK.
    الـ anon key آمن للـ browser (بيحترم RLS policies).
    """
    from company_identity import public_identity
    return jsonify({
        'branding': public_identity(),
        'supabase_url':      os.getenv('SUPABASE_PUBLIC_URL') or os.getenv('SUPABASE_URL'),
        'supabase_anon_key': os.getenv('SUPABASE_ANON_KEY'),
        'vapid_public_key':  os.getenv('VAPID_PUBLIC_KEY', ''),
    })


@app.route('/api/company/brand-logo')
def company_brand_logo():
    from company_identity import brand_file
    path = brand_file()
    if path is None:
        return Response(status=404)
    # Preserve the original logo bytes; the legacy .png file contains JPEG data.
    with path.open('rb') as stream:jpeg=stream.read(3)==b'\xff\xd8\xff'
    return send_file(str(path), mimetype='image/jpeg' if jpeg else 'image/png', max_age=300)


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
from core import (  # noqa: E402
    db, supabase, supabase_auth,
    success_response, error_response,
    require_auth, check_role, audit_log, rate_limit, cached_response,
    paginated, paginated_response, PAGE_SIZE_MAX,  # noqa: F401
    _invalidate_lock_cache, invalidate_role_cache,
    lang_of, invalidate_lang_cache,  # noqa: F401
    # بنية تحتية مشتركة اتنقلت للنواة كمان
    send_email, fire_webhooks, webhook_url_problem, send_push_to_employee, _ip_rate_ok, _client_ip,  # noqa: F401
    _my_role, has_permission, require_permission,  # noqa: F401
    deny_private_assign, hidden_lead_owner_ids, invalidate_private_teams,  # noqa: F401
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
from modules.company_agents import bp as company_agents_bp
from modules.company_chat import bp as company_chat_bp
from modules.offplan_catalog import bp as offplan_catalog_bp
from modules.market_data import bp as market_data_bp
from modules.agent_chat import bp as agent_chat_bp  # noqa: E402
from modules.system_health import bp as system_health_bp  # noqa: E402
from modules.bot_admin import bp as bot_admin_bp  # noqa: E402
from modules.api_docs import bp as api_docs_bp  # noqa: E402
from modules.reports import bp as reports_bp  # noqa: E402
from modules.leads import (bp as leads_bp, lead_guard, _partner_can_access_lead, _public_feed, notify_lead_assigned, score_lead_ml)  # noqa: E402,F401
from modules.admin_tools import bp as admin_tools_bp  # noqa: E402
from modules.profile import (bp as profile_bp, _gate_document_download, _clean_uuid)  # noqa: E402,F401
from modules.ads import (bp as ads_bp, _auto_assign_lead, _ingest_campaign_leads, _fetch_facebook_lead, FB_VERIFY_TOKEN, FB_APP_SECRET)  # noqa: E402,F401
from modules.listings import (bp as listings_bp, FEED_TOKEN, generate_pf_xml, scrape_listing_from_url)  # noqa: E402,F401
from modules.attendance import (bp as attendance_bp, REQUIRE_GPS_CHECKIN, OFFICE_LAT, OFFICE_LNG, OFFICE_RADIUS_M, haversine_m)  # noqa: E402,F401
# ⚠️ الأسماء دي مستوردة عن قصد وإن كانت مش كلها مستخدمة هنا:
# الاختبارات بتوصلها عن طريق `app.<name>` — نفس الاتفاق المتبع مع `core`.
from modules.auth_session import bp as auth_session_bp  # noqa: E402
from modules.ref_links import bp as ref_links_bp  # noqa: E402
from modules.billing_tap import bp as billing_tap_bp  # noqa: E402
from modules.files import (bp as files_bp, sign_file_url, _file_sig,  # noqa: E402,F401
                          _storage_path, _files_url, _SIGN_TTL, _FILE_SIGN_KEY,
                          _SIGNED_PREFIXES)

for _bp in (accounting_bp, offers_bp, messaging_bp, gamification_bp,
            company_agents_bp, company_chat_bp, offplan_catalog_bp, market_data_bp, agent_chat_bp, system_health_bp, bot_admin_bp, api_docs_bp, files_bp, attendance_bp, listings_bp, ads_bp, profile_bp, admin_tools_bp, leads_bp, reports_bp, auth_session_bp, ref_links_bp, billing_tap_bp):
    app.register_blueprint(_bp)


@app.errorhandler(Exception)
def handle_global_exception(e):
    """Keep the original exception for the shared 5xx response reporter."""
    from werkzeug.exceptions import HTTPException

    status_code = e.code if isinstance(e, HTTPException) else 500
    if status_code < 500:
        return error_response(str(e), status_code)
    g.server_error_exception = e
    return error_response("Internal server error occurred.", status_code)


@app.after_request
def record_server_error_response(response):
    """Report returned and unhandled 5xx once, in the request's tenant context."""
    if response.status_code < 500 or getattr(g, 'server_error_recorded', False):
        return response
    g.server_error_recorded = True
    import traceback
    from core import get_tenant

    e = getattr(g, 'server_error_exception', None)
    payload = response.get_json(silent=True) if response.is_json else None
    message = (payload.get('message') if isinstance(payload, dict) else None)
    message = str(e) if e is not None else str(message or response.status)
    error_stack = ''.join(traceback.format_exception(type(e), e, e.__traceback__)) if e else ''
    logger.error('HTTP %s %s %s: %s', response.status_code, request.method,
                 request.path, message,
                 exc_info=(type(e), e, e.__traceback__) if e else None)

    row = {
        'error_message': message,
        'error_stack': error_stack,
        'endpoint': request.path,
        'method': request.method,
        'user_id': getattr(request, 'user_id', None),
        'ip_address': _client_ip(),
        'user_agent': request.headers.get('User-Agent', '')[:500],
    }
    org_id = get_tenant() or os.getenv('DEFAULT_ORG_ID')
    if org_id:
        row['organization_id'] = str(org_id)
    try:
        # No background thread: keep the tenant context and persist before returning.
        db.table('system_error_logs').insert(row).execute()
    except Exception as db_err:
        logger.error('Failed to save server error log: %s', db_err, exc_info=True)

    with quiet('إنذار خطأ السيرفر'):
        import alerting
        error_type = type(e).__name__ if e else 'HTTP%s' % response.status_code
        route = request.url_rule.rule if request.url_rule else request.path
        alerting.send(
            'عطل في السيرفر — %s' % error_type,
            f'المسار: {request.method} {request.path}  |  الخطأ: {message[:300]}',
            key='http500:%s@%s' % (error_type, route))
    return response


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















# مركز التقارير — مصدر واحد لكل تقرير قابل للتصدير.
#
# ⚠️ كانت كل شاشة بتعمل تصديرها بنفسها من البيانات اللي قدامها في
# المتصفح — يعني التقرير بيطلع بالصفحة المعروضة بس (٢٥ صف)، وناقص
# أي عمود مش معروض في الجدول. وأقسام كتير (العمليات، العقارات،
# المشاريع، المطورين، البوت) ماكانش ليها تصدير أصلاً. المصدر هنا
# بيرجّع البيانات كاملة من القاعدة مباشرة، فالتقرير بيبقى كل الصفوف
# وكل الأعمدة مهما كان المعروض على الشاشة.



















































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
            msg_res = db.table('whatsapp_messages').select('lead_id,direction,wa_status').in_('lead_id', chunk).execute()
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
            elif dir_ == 'outbound' and whatsapp_client.is_contact(m):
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

def _whatsapp_send_status(result):
    """A provider ID confirms acceptance. A lost acknowledgement must not cause a resend."""
    if not isinstance(result, dict):
        return 'unknown'
    if result.get('skipped') is True:
        return 'skipped'
    if result.get('ok') is True:
        message_id = result.get('message_id')
        return 'sent' if isinstance(message_id, str) and message_id.strip() else 'unknown'
    status = result.get('status')
    if (result.get('ok') is not False or result.get('error') == 'request_failed'
            or (isinstance(status, int) and 200 <= status < 300)):
        return 'unknown'
    return 'failed'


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

    blocked = lead_guard(lead_id)
    if blocked:
        return blocked

    # جيب بيانات الليد
    lead = db.table('leads').select('*').eq('id', lead_id).single().execute()
    if not lead.data:
        return jsonify({'error': 'Lead not found'}), 404

    template = None
    if template_id:
        templates = db.table('message_templates').select('*').eq(
            'id', template_id
        ).limit(1).execute().data
        if not templates:
            return error_response('قالب واتساب غير موجود', 404)
        template = templates[0]
        message = _render_template_vars(template['template_text'], lead.data)
    elif not isinstance(message, str) or not message.strip():
        return error_response('محتاجين المستلم ونص الرسالة', 400)
    if not lead.data.get('phone_clean'):
        return error_response('رقم الواتساب غير صحيح', 400)

    try:
        if template:
            wa_resp = whatsapp_client.send_template(
                lead.data['phone_clean'], template['name'], language=template.get('language', 'ar'))
        else:
            wa_resp = whatsapp_client.send_text(lead.data['phone_clean'], message)
    except Exception as exc:
        logger.warning('WhatsApp send outcome unknown (%s)', type(exc).__name__)
        wa_resp = None
    wa_status = _whatsapp_send_status(wa_resp)

    # سجل الرسالة
    db.table('whatsapp_messages').insert({
        'lead_id': lead_id,
        'employee_id': request.user_id,
        'direction': 'outbound',
        'message_text': message,
        'message_type': 'template' if template_id else 'text',
        'template_name': template['name'] if template else None,
        'wa_message_id': wa_resp['message_id'] if wa_status == 'sent' else None,
        'wa_status': wa_status,
    }).execute()
    if wa_status != 'sent':
        message, code = {
            'skipped': ('واتساب الشركة لسه مش متربط', 503),
            'failed': ('لم يكتمل إرسال رسالة واتساب', 502),
            'unknown': ('حالة الإرسال غير مؤكدة، راجع واتساب قبل إعادة الإرسال', 409),
        }[wa_status]
        return jsonify(status='error', success=False, message=message, wa_status=wa_status,
                       retryable=False, timestamp=datetime.utcnow().isoformat()), code

    if template:
        db.table('message_templates').update({
            'times_used': (template.get('times_used') or 0) + 1
        }).eq('id', template_id).execute()
    _public_feed(request.user_id, 'whatsapp_sent', 'أرسل واتساب', '💬', lead_id)

    # حدّث الليد
    db.table('leads').update({
        'status': 'contacted' if lead.data['status'] == 'new' else lead.data['status'],
        'last_contact_at': datetime.utcnow().isoformat(),
        'contact_count': (lead.data.get('contact_count') or 0) + 1,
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
        'wa_status': wa_status,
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





































# ═══════════════════════════════════════════════════════════════
# AI BOT ADMIN ENDPOINTS
# ═══════════════════════════════════════════════════════════════





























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
    return create_employee_record(request.json or {})


def create_employee_record(data):
    """Shared account creation for authenticated admin and company-chat entry points."""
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

    if os.getenv('CRM_LICENSE_REQUIRED')=='1':
        import core
        from rental_billing import assert_new_seat,RentalError
        try:assert_new_seat(core.get_tenant() or os.getenv('DEFAULT_ORG_ID'))
        except RentalError as exc:return error_response(str(exc),exc.status)
        except Exception:
            logger.exception('Unable to verify seat limit before account creation')
            return error_response('تعذر تأكيد حد الحسابات؛ لم ينشأ حساب جديد',503)

    # Creation must never take over an existing identity, including another tenant.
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
            return error_response('الإيميل مسجّل بالفعل؛ لم يتغير الحساب أو الباسورد. استخدم إدارة الحساب الموجود أو إيميل مختلف', 409)
        else:
            logger.warning('Account creation failed: %s', type(ce).__name__)
            return error_response('تعذّر إنشاء حساب الدخول؛ لم يتم تعديل أي حساب موجود', 502)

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
    if data.get('phone'):
        full_emp['phone'] = str(data['phone']).strip()[:40]
    try:
        result = db.table('employees').insert(full_emp).execute()
    except Exception as ie:
        with quiet():
            app.logger.warning(f'employee upsert full failed: {ie} — retry minimal')
        try:
            result = db.table('employees').insert({
                'id': user_id, 'email': email, 'full_name': full_name, 'role': role,
                **({'phone': full_emp['phone']} if 'phone' in full_emp else {}),
            }).execute()
        except Exception as ie2:
            try:
                persisted=db.table('employees').select('*').eq('id',user_id).maybe_single().execute().data
            except Exception:
                logger.exception('New employee persistence outcome is uncertain; identity preserved')
                return error_response('نتيجة حفظ الموظف غير مؤكدة؛ يحتاج مسؤول النظام مراجعتها قبل إعادة المحاولة',503)
            if persisted and str(persisted.get('id'))==str(user_id):
                return success_response(persisted,'تم إنشاء الموظف بنجاح',201)
            # Compensate only this freshly created identity; never adopt/delete a preexisting one.
            try:supabase.auth.admin.delete_user(user_id)
            except Exception:
                logger.exception('New employee identity needs cleanup after failed persistence')
                return error_response('تعذر إكمال الحساب؛ يحتاج مسؤول النظام مراجعة حساب الدخول الجديد',503)
            logger.warning('New employee row rejected; new Auth identity removed (%s)',type(ie2).__name__)
            return error_response('تعذر حفظ الموظف؛ لم يترك حساب دخول غير مكتمل',409)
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
        if 'team_id' in updates:
            _denied = _team_change_denied(user_id, updates['team_id'])
            if _denied:
                return _denied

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


# ═══════════════════════════════════════════════════════════════════
#  /api/live — «فيه جديد؟» (تقرير المراجعة ٥ أكتوبر: التحديث كان كل ٤٥ ثانية)
# ═══════════════════════════════════════════════════════════════════
#
#  الواجهة بتسأل هنا كل ٥ ثواني وبتعيد تحميل الشاشة **بس** لو الختم
#  اتغيّر. الرد صغير جدًا (٣ تواريخ)، ومتخزّن ٣ ثواني في كل worker —
#  الأختام لكل شركة مش لكل مستخدم، فعشرين تبويب = نفس الاستعلامات.
#
#  ليه مش SSE/WebSocket: gunicorn شغّال ٤×٨ = ٣٢ thread بس، واتصال
#  مفتوح لكل تبويب كان هياكل نصهم ويوقّف باقي النظام. سؤال صغير كل ٥
#  ثواني أرخص من الشاشات التقيلة اللي كانت بتتحمّل كل ٤٥ ثانية من غير
#  ما يكون فيه جديد.
_LIVE_CACHE = {}          # شركة → (وقت, أختام) — الكاش لكل شركة، مش مشترك بينهم
_LIVE_LOCK = threading.Lock()


def _live_stamp(table, col):
    rows = db.table(table).select(col).order(col, desc=True).limit(1).execute().data or []
    return rows[0][col] if rows else None


@app.route('/api/live', methods=['GET'])
@require_auth
def live_stamps():
    now = time.time()
    from core import get_tenant
    org = get_tenant() or '-'
    with _LIVE_LOCK:
        hit = _LIVE_CACHE.get(org)
        if hit and now - hit[0] < 3:
            return success_response(hit[1])
    data = {}
    for topic, table, col in (('leads', 'leads', 'updated_at'), ('notes', 'lead_notes', 'created_at'),
                              ('feed', 'activity_feed', 'created_at'), ('workflows', 'workflows', 'updated_at')):
        try:
            data[topic] = _live_stamp(table, col)
        except Exception:
            logger.warning('/api/live: ختم %s مااتقراش', topic, exc_info=True)
            data[topic] = None
    with _LIVE_LOCK:
        _LIVE_CACHE[org] = (now, data)
    return success_response(data)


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

        # ⚠️ كان من `actions_log` بـ`deal_closed` — وده أكشن مابيتكتبش
        # تقريبًا (الصفقات بتتسجّل في «المعاملات»)، فالرسم كان صفر دايمًا.
        # المصدر الحقيقي: `transactions` بتاريخ العقد (أو الإنشاء لو فاضي).
        deals_trend = db.table('transactions') \
            .select('created_at, contract_date') \
            .or_(f'and(contract_date.gte.{pgrst_lit(week_ago)},contract_date.lte.{pgrst_lit(today.isoformat())}),'
                 f'and(contract_date.is.null,created_at.gte.{pgrst_lit(week_ago)})') \
            .limit(5000).execute()
        for _t in (deals_trend.data or []):
            _t['created_at'] = _t.get('contract_date') or _t.get('created_at')

        # 3. Top Performers (XP Based)
        # `total_messages`/`total_calls` لازمين لرسم مقارنة الفريق —
        # من غيرهم المحورين كانوا صفر لكل الناس.
        top_hunters = db.table('employees') \
            .select('full_name, level, total_xp, total_deals, total_messages, total_calls') \
            .in_('role', ['sales_agent', 'telesales']) \
            .eq('is_active', True) \
            .order('total_xp', desc=True) \
            .limit(5) \
            .execute()

        # عدد الفريق الحقيقي. الواجهة كانت بتعرض `hunters.length` تحت
        # عنوان «فريق نشط» — و`top_hunters` محدودة بـ٥، فالرقم كان
        # بيقول ٥ دايماً مهما كان الفريق ١٣ أو ١٧. مقياس ثابت بيدّعي
        # إنه بيقيس حاجة.
        team_active = 0
        with quiet():
            _t = db.table('employees').select('id', count='exact').in_(
                'role', ['sales_agent', 'telesales']).eq('is_active', True).limit(1).execute()
            team_active = _t.count or 0

        # 4. Lead Efficiency (Conversion Rate)
        # Logic: (Deals Won / Total Contacted Leads) * 100
        # We perform these calculations on the backend to keep the Flutter UI light

        # 5. Conversion Funnel
        # ⚠️ القمع على الليدز **المتوزّعة** بس. كان على الكل، فـ«جديد»
        # بيقول ١٠,٤٢٥ — منهم ~٩,٠٠٠ في المخزن محدش لمسهم، والقمع
        # بيبان كأن الفريق فاقد ٩٩٪ من ليداته. المخزن رقمه جنب المسار.
        funnel_order = ['new', 'no_answer', 'contacted', 'interested', 'meeting_set',
                        'negotiation', 'hot', 'closed_won', 'closed_lost', 'rejected']
        funnel = {}
        for st in funnel_order:
            with quiet():
                _r = db.table('leads').select('id', count='exact').eq('is_active', True).eq(
                    'status', st).not_.is_('assigned_to', 'null').limit(1).execute()
                funnel[st] = _r.count or 0

        # 6. Campaign Performance
        # ⚠️ كانت من جدول `projects` — وهو فاضي، فالكارت كان «لا توجد
        # حملات» دايمًا. الحملة الحقيقية على الليد هي `utm_campaign`
        # (جاية من فيسبوك). بنجمّع بالاسم بعد توحيد الحروف.
        campaign_stats = []
        try:
            rows = db.table('leads').select('utm_campaign, status').eq(
                'is_active', True).not_.is_('utm_campaign', 'null').limit(20000).execute().data or []
            agg = {}
            for r in rows:
                nm = (r.get('utm_campaign') or '').strip()
                if not nm:
                    continue
                a = agg.setdefault(nm.lower(), {'name': nm, 'total': 0, 'won': 0})
                a['total'] += 1
                if r.get('status') == 'closed_won':
                    a['won'] += 1
            for a in sorted(agg.values(), key=lambda x: -x['total'])[:10]:
                a['rate'] = round(a['won'] / a['total'] * 100, 1) if a['total'] else 0
                campaign_stats.append(a)
        except Exception:
            logger.warning('لوحة التحكم: أداء الحملات فشل', exc_info=True)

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
        hidden = hidden_lead_owner_ids(request.user_id)
        for lid in lead_ids:
            lead = db.table('leads').select('id, name, assigned_to, status').eq('id', lid).single().execute()
            if not lead.data or str(lead.data.get('assigned_to') or '') in hidden:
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


def _team_change_denied(employee_id, new_team_id):
    """نقل موظف من/لفريق خاص = للمالك بس.

    من غير الفحص ده، أي أدمن يضيف نفسه للفريق الخاص ويشوف ليدزه —
    أو يطلّع عضو منه فتتكشف ليداته. الإخفاء كله كان هيبقى شكلي.
    """
    try:
        if is_accounts_owner(request.user_id):
            return None
        cur = db.table('employees').select('team_id').eq('id', employee_id).limit(1).execute().data or []
        if isinstance(cur, dict):
            cur = [cur]
        ids = [x for x in [new_team_id, (cur[0].get('team_id') if cur else None)] if x]
        if ids and db.table('teams').select('id').in_('id', ids).eq('is_private', True).execute().data:
            return error_response('الفرق الخاصة للمالك بس', 403)
    except Exception:
        logger.error('تعذّر فحص تغيير الفريق', exc_info=True)
        return error_response('تعذّر التأكد من الصلاحية — جرّب تاني', 503)
    return None


# ═══════ الفرق الخاصة (المالك بس) — شوف الشرح في core.py ═══════
def _private_teams_owner(f):
    from functools import wraps
    @wraps(f)
    @require_auth
    def wrapped(*args, **kwargs):
        if not is_accounts_owner(request.user_id):
            return error_response('🔒 الفرق الخاصة للمالك بس', 403)
        return f(*args, **kwargs)
    return wrapped

@app.route('/api/private-teams', methods=['GET'])
@_private_teams_owner
def private_teams_list():
    teams = db.table('teams').select('id, name, color, created_at').eq(
        'is_private', True).eq('is_active', True).order('created_at').execute().data or []
    members = []
    if teams:
        members = db.table('employees').select('id, full_name, role, team_id, avatar_url').in_(
            'team_id', [t['id'] for t in teams]).execute().data or []
    for t in teams:
        t['members'] = [m for m in members if m.get('team_id') == t['id']]
    return success_response({'teams': teams})


@app.route('/api/private-teams', methods=['POST'])
@_private_teams_owner
@audit_log('private_team_create', target_type='team')
def private_team_create():
    name = ((request.get_json(silent=True) or {}).get('name') or '').strip()[:60]
    if not name:
        return error_response('اسم الفريق مطلوب', 400)
    import uuid
    slug = 'private-' + uuid.uuid4().hex[:10]
    row = db.table('teams').insert({'name': name, 'slug': slug, 'is_private': True,
                                    'color': '#D4AF37'}).execute().data
    invalidate_private_teams()
    return success_response((row or [{}])[0], 'تم إنشاء الفريق', 201)


@app.route('/api/private-teams/<team_id>', methods=['DELETE'])
@_private_teams_owner
@audit_log('private_team_delete', target_type='team')
def private_team_delete(team_id):
    # الأعضاء بيرجعوا موظفين عاديين، وليدزهم بتبان للإدارة تاني.
    db.table('employees').update({'team_id': None}).eq('team_id', team_id).execute()
    db.table('teams').update({'is_active': False}).eq('id', team_id).eq('is_private', True).execute()
    invalidate_private_teams()
    return success_response(None, 'تم حذف الفريق')


@app.route('/api/private-teams/<team_id>/members', methods=['POST'])
@_private_teams_owner
@audit_log('private_team_add_member', target_type='team')
def private_team_add_member(team_id):
    emp_id = (request.get_json(silent=True) or {}).get('employee_id')
    if not emp_id:
        return error_response('اختار الموظف', 400)
    t = db.table('teams').select('id').eq('id', team_id).eq('is_private', True).eq(
        'is_active', True).limit(1).execute().data
    if not t:
        return error_response('الفريق غير موجود', 404)
    res = db.table('employees').update({'team_id': team_id}).eq('id', emp_id).execute()
    if not res.data:
        return error_response('الموظف غير موجود', 404)
    invalidate_private_teams()
    return success_response(None, 'تمت الإضافة للفريق')


@app.route('/api/private-teams/<team_id>/distribute', methods=['POST'])
@_private_teams_owner
@audit_log('private_team_distribute', target_type='team')
def private_team_distribute(team_id):
    """يوزّع ليدز من المخزن (مش متعيّنة) على الفريق بالتساوي، أو على عضو واحد.

    Body: {"count": 50, "employee_id": "<اختياري — عضو في الفريق>"}
    الأحدث الأول، زي التوزيع اليدوي بالنطاق.
    """
    body = request.get_json(silent=True) or {}
    try:
        count = int(body.get('count') or 0)
    except (TypeError, ValueError):
        return error_response('العدد لازم يكون رقم', 400)
    if count < 1 or count > 2000:
        return error_response('العدد لازم يكون من 1 لـ2000', 400)
    members = db.table('employees').select('id').eq('team_id', team_id).eq(
        'is_active', True).execute().data or []
    member_ids = [m['id'] for m in members]
    target = body.get('employee_id') or None
    if target:
        if target not in member_ids:
            return error_response('الموظف ده مش في الفريق', 400)
        member_ids = [target]
    if not member_ids:
        return error_response('الفريق مافيهوش أعضاء نشطين', 400)
    rows = db.table('leads').select('id').is_('assigned_to', 'null').eq(
        'is_active', True).order('created_at', desc=True).limit(count).execute().data or []
    if not rows:
        return error_response('مفيش ليدز في المخزن للتوزيع', 404)
    buckets = {m: [] for m in member_ids}
    for i, r in enumerate(rows):
        buckets[member_ids[i % len(member_ids)]].append(r['id'])
    now_iso = datetime.utcnow().isoformat()
    per = {}
    for emp, ids in buckets.items():
        for i in range(0, len(ids), 200):
            # `is_('assigned_to','null')` تاني: لو حد سحب ليد في النص
            # مانسرقهوش منه.
            db.table('leads').update({'assigned_to': emp, 'assigned_at': now_iso}).in_(
                'id', ids[i:i + 200]).is_('assigned_to', 'null').execute()
        per[emp] = len(ids)
        if ids:
            with quiet():
                notify_lead_assigned(emp, f'{len(ids)} ليد', None, None)
    return success_response({'assigned': len(rows), 'per_member': per},
                            f'اتوزّع {len(rows)} ليد ✅')


@app.route('/api/private-teams/<team_id>/members/<employee_id>', methods=['DELETE'])
@_private_teams_owner
@audit_log('private_team_remove_member', target_type='team')
def private_team_remove_member(team_id, employee_id):
    db.table('employees').update({'team_id': None}).eq('id', employee_id).eq('team_id', team_id).execute()
    invalidate_private_teams()
    return success_response(None, 'اتشال من الفريق')


@app.route('/api/teams/<team_id>/members', methods=['POST'])
@check_role(['admin', 'manager'])
def add_team_member(team_id):
    """ضيف موظف لفريق."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    if not employee_id:
        return error_response('employee_id required')
    _denied = _team_change_denied(employee_id, team_id)
    if _denied:
        return _denied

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
        import push_i18n
        events = result.data or []
        for event in events:
            event['title_en'] = push_i18n.inbox_english(event.get('title'), 'Work update')
            event['message_en'] = push_i18n.inbox_english(event.get('message'), 'Open the related item to view details.')
        return success_response({
            'events': events,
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
        price_lookup = {'pro': os.getenv('STRIPE_PRICE_PRO'),
                        'enterprise': os.getenv('STRIPE_PRICE_ENTERPRISE')}
        if plan not in price_lookup or not price_lookup[plan]:
            return error_response('الخطة غير مهيأة من مسؤول النظام', 400)
        emp = db.table('employees').select('organization_id, email').eq(
            'id', request.user_id).single().execute()
        org_id = (emp.data or {}).get('organization_id', request.user_id)
        session = stripe.checkout.Session.create(
            mode='subscription',
            line_items=[{'price': price_lookup[plan], 'quantity': 1}],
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
        rows = q.execute().data
        if any(r.get('catalog_source_id') for r in rows or []):
            import core
            from offplan_assets import replace_urls
            rows, _ = replace_urls(str(core.get_tenant() or core._org_for_user(request.user_id)), rows)
        return success_response({'developers': rows})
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
        status = request.args.get('status')
        search = request.args.get('search', '').strip()
        rows = []
        while True:
            # Lists need one cover and summary fields. Full descriptions, amenity
            # payloads and payment plans belong to the selected project only.
            cols = 'id,name,developer,location,city,lat,lng,total_units,sold_units,handover_date,price_from,price_to,status,images,source,created_at'
            q = db.table('offplan_projects').select(cols).order('created_at', desc=True).order('id')
            if status:
                q = q.eq('status', status)
            if search:
                q = q.or_(or_ilike(('name', 'developer', 'location'), search))
            batch = q.range(len(rows), len(rows) + 999).execute().data or []
            for row in batch:
                row = {k: v for k, v in row.items() if k in cols.split(',')}
                row['images'] = (row.get('images') or [])[:1]
                row['_list_summary'] = True
                rows.append(row)
            if len(batch) < 1000:
                break
        if any(r.get('source') == 'reelly_chrome' for r in rows):
            import core
            from offplan_assets import replace_urls
            rows, _ = replace_urls(str(core.get_tenant() or core._org_for_user(request.user_id)), rows)
        return success_response({'projects': rows})
    except Exception as exc:
        logger.warning('Offplan list unavailable: %s', type(exc).__name__)
        return error_response('تعذر تحميل المشاريع، حاول مرة أخرى', 500)


@app.route('/api/offplan/<project_id>', methods=['GET'])
@require_auth
def get_offplan_project(project_id):
    try:
        rows = db.table('offplan_projects').select('*').eq('id', project_id).limit(1).execute().data or []
        if not rows:
            return error_response('المشروع غير موجود', 404)
        row = rows[0]
        if row.get('source') == 'reelly_chrome':
            import core
            from offplan_assets import replace_urls
            row, _ = replace_urls(str(core.get_tenant() or core._org_for_user(request.user_id)), row)
        return success_response({'project': row})
    except Exception as exc:
        logger.warning('Offplan detail unavailable: %s', type(exc).__name__)
        return error_response('تعذر تحميل تفاصيل المشروع', 500)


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

        denied = deny_private_assign(request.user_id, agent_id)
        if denied:
            return denied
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
        bad = webhook_url_problem(url)
        if bad:
            return error_response(bad, 400)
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
        if 'url' in allowed:
            bad = webhook_url_problem(allowed['url'])
            if bad:
                return error_response(bad, 400)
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































# ==================== AD WEBHOOK — LEAD INGESTION ====================
# Facebook Lead Ads webhook + Generic webhook for any platform
# الليدز بتنزل تلقائي من الإعلانات وتتربط بالحملة





# ═══════════════════════════════════════════════════════════════
#  أداء إعلانات ميتا
# ═══════════════════════════════════════════════════════════════



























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
        denied = deny_private_assign(request.user_id, to_agent)
        if denied:
            return denied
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
import core as _activity_core

_admin_ids_cache = {}
_admin_ids_lock = _th_notify.Lock()

def _notify_admin_ids():
    now = _time_notify.time()
    org = _activity_core.get_tenant() or _activity_core.tenant_default()
    with _admin_ids_lock:
        cached = _admin_ids_cache.get(org)
        if cached and cached[1] > now:
            return cached[0]
    try:
        r = db.table('employees').select('id').in_('role', ['admin', 'owner']).eq('is_active', True).execute()
        ids = [x['id'] for x in (r.data or [])]
    except Exception:
        ids = []
    with _admin_ids_lock:
        if len(_admin_ids_cache) > 500:
            _admin_ids_cache.clear()
        _admin_ids_cache[org] = (ids, now + 300)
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
    (re.compile(r'/api/actions/call$'), 'سجّل مكالمة'),
    (re.compile(r'/api/actions/whatsapp$'), 'بعت واتساب'),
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

_ACT_DENY = re.compile(r'/(lock|unlock|position|presence|heartbeat|keepalive|notifications|push-token|push-test|high[-_]?five|stamina|typing|ping|seen|read|_clientlog)\b')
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
                    send_push_to_employee(a, '🔔 نشاط موظف', msg, '/notifications',
                                          staff_activity=True)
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
            org, *args = item
            _activity_core.run_with_tenant(org, _notify_admins_action, *args)
        except Exception:
            logger.debug('عطل مكتوم في عامل الإشعارات', exc_info=True)
        finally:
            _notify_q.task_done()


_th_notify.Thread(target=_notify_worker, daemon=True,
                  name='admin-notify').start()


def _queue_notify_action(uid, actor, method, path):
    try:
        org = _activity_core.get_tenant() or _activity_core.tenant_default()
        _notify_q.put_nowait((org, uid, actor, method, path))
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


def _presence_notice(owner, event, title, message, employee, session_id=None):
    """Keep presence visible in the inbox even when a device is offline."""
    if session_id is not None:
        existing = db.table('activity_feed').select('id').eq(
            'employee_id', owner).eq('event_type', event).eq(
                'metadata->>session_id', str(session_id)).limit(1).execute()
        if existing.data:
            return
    db.table('activity_feed').insert({
        'employee_id': owner, 'event_type': event, 'title': title,
        'message': message, 'icon': '🔵' if event == 'employee_signed_in' else '⚪',
        'is_public': False,
        'metadata': {'actor_id': employee, 'session_id': session_id, 'url': '/notifications'},
    }).execute()
    send_push_to_employee(owner, title, message, url='/notifications', staff_presence=True)


def _log_activity(uid, method, path, status, duration_ms, ip, ua):
    with quiet('تسجيل النشاط', level='debug'):
        db.table('activity_log').insert({
            'employee_id': uid, 'method': method, 'path': path,
            'status': status, 'duration_ms': duration_ms,
            'ip_address': ip, 'user_agent': (ua or '')[:200],
        }).execute()

    if status >= 400:
        return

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
        session = db.table('work_sessions').select('id').eq('employee_id', uid).order(
            'last_seen_at', desc=True).limit(1).execute().data or []
        session_id = session[0]['id'] if session else None
        for oid in owners:
            _presence_notice(oid, 'employee_signed_in', '🔵 دخول للنظام',
                             f'{name} فتح النظام دلوقتي', uid, session_id)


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
            target=_activity_core.run_with_tenant,
            args=(_activity_core.get_tenant() or _activity_core.tenant_default(),
                  _log_activity, uid, request.method, path[:300], response.status_code,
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


@app.route('/api/security/screenshot', methods=['POST'])
@require_auth
def screenshot_reported():
    """بيسجّل إن مستخدم ضغط زرار لقطة الشاشة.

    ⚠️⚠️ **اقرا الحدود دي قبل ما تبني عليها قرار.**

    اللقطة نفسها **مستحيل** السيرفر يعرفها: بياخدها نظام التشغيل،
    ومفيش أي طلب بيتبعت، والمتصفح نفسه مش شايفها. مفيش موقع في
    الدنيا يقدر يكتشفها.

    اللي المسار ده بيسجّله حاجة تانية: **ضغطة الزرار**.

    بيمسك:
      • Windows — PrintScreen
      • Windows — Win+Shift+S (أداة القص)
      • macOS   — Cmd+Shift+3 / 4 / 5

    ⚠️ **مابيمسكش**:
      • الموبايل خالص (زراير الجهاز مش بتوصل للصفحة)
      • تصوير الشاشة بموبايل تاني
      • أدوات تسجيل خارجية
      • ولو المستخدم قفل الجافاسكربت

    يعني: تسجيلة هنا = لقطة شبه أكيدة. **وغياب التسجيلة مش دليل
    على إن مفيش لقطة.** ده الفرق اللي لو اتنسي، حد يتظلم.

    السجل بيروح لـ`admin_audit_log` (شاشة التدقيق) وبيتبعت إنذار
    على ديسكورد.
    """
    body = request.get_json(silent=True) or {}
    _how = str(body.get('how') or '?')[:40]
    _page = str(body.get('page') or '?')[:60]

    _name, _email = '', ''
    with quiet('اسم صاحب اللقطة'):
        _e = db.table('employees').select('full_name, email').eq(
            'id', request.user_id).limit(1).execute().data
        if _e:
            _name = _e[0].get('full_name') or ''
            _email = _e[0].get('email') or ''

    with quiet('تسجيل لقطة الشاشة'):
        db.table('admin_audit_log').insert({
            'admin_id': request.user_id,
            'action': 'screenshot_key',
            'target_type': 'screen',
            'target_id': _page,
            'ip_address': _client_ip(),
            'user_agent': request.headers.get('User-Agent', '')[:300],
            'details': {'how': _how, 'page': _page,
                        'name': _name, 'email': _email},
        }).execute()

    logger.warning('لقطة شاشة: %s (%s) · %s · %s', _name, _email, _how, _page)

    # ⚠️ الكتم ٣٠ دقيقة لكل موظف — مش لكل ضغطة. اللي بيصوّر ٢٠ لقطة
    # في دقيقتين مش محتاج ٢٠ رسالة، محتاج رسالة واحدة تقول إنه بيعمل
    # كده دلوقتي.
    with quiet('إنذار لقطة الشاشة'):
        import alerting
        alerting.send(
            'لقطة شاشة من النظام',
            f'{_name or request.user_id} ({_email})  ·  {_how}  ·  الصفحة: {_page}',
            key='shot:' + str(request.user_id))

    return ('', 204)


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
            if s.get('employee_id') in owners:
                db.rpc('mark_session_notified', {'p_session': s['session_id']}).execute()
                continue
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
                _presence_notice(oid, 'employee_session_ended',
                                 f'⚪ انتهى نشاط {name}', body,
                                 s['employee_id'], s['session_id'])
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

