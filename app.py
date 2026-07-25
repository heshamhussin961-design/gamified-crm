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
import csv
import hashlib
import hmac
import io
import json
import logging
import math
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from functools import wraps

from flask import (
    Flask,
    Response,
    jsonify,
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
import firebase_client  # noqa: E402
import ml_scoring  # noqa: E402
import sms_client  # noqa: E402
import wa_gateway  # noqa: E402
import whatsapp_client  # noqa: E402

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10MB max upload size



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
        pass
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
GPS_MAX_ACCURACY_M = _env_num('GPS_MAX_ACCURACY_METERS', 100, int)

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
_ip_rate_bucket: dict[tuple, list] = {}
_ip_rate_lock = threading.Lock()


def _client_ip() -> str:
    fwd = request.headers.get('X-Forwarded-For', '')
    if fwd:
        return fwd.split(',')[0].strip()
    return request.remote_addr or 'unknown'


def _ip_rate_ok(key: str, max_per_min: int = 30) -> bool:
    """True لو الطلب مسموح. نافذة منزلقة دقيقة واحدة لكل IP."""
    now = time.time()
    bucket_key = (key, _client_ip())
    with _ip_rate_lock:
        hits = _ip_rate_bucket.setdefault(bucket_key, [])
        cutoff = now - 60
        hits[:] = [t for t in hits if t > cutoff]
        if len(hits) >= max_per_min:
            return False
        hits.append(now)
        # تنضيف دوري بسيط عشان الذاكرة ما تكبرش
        if len(_ip_rate_bucket) > 5000:
            for k in [k for k, v in _ip_rate_bucket.items() if not v or v[-1] < cutoff]:
                _ip_rate_bucket.pop(k, None)
    return True


# ─── فئات المستندات الشخصية الحسّاسة (لصاحبها وللأدمن فقط) ───
_PERSONAL_DOC_CATS = {'passport', 'emirates_id', 'visa', 'salary_cert', 'contract', 'id'}


def _is_admin_user():
    """هل المستخدم الحالي أدمن؟"""
    try:
        r = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        return (r.data or {}).get('role') == 'admin'
    except Exception:
        return False


# ─── Send email (fire-and-forget, silently fails if SMTP not configured) ───
def send_email(to: str, subject: str, body_html: str) -> None:
    if not SMTP_HOST or not SMTP_USER:
        return

    def _send():
        with contextlib.suppress(Exception):
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = SMTP_FROM
            msg['To'] = to
            msg.attach(MIMEText(body_html, 'html', 'utf-8'))
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as srv:
                srv.ehlo()
                srv.starttls()
                srv.login(SMTP_USER, SMTP_PASS)
                srv.sendmail(SMTP_FROM, [to], msg.as_string())

    threading.Thread(target=_send, daemon=True).start()


# ─── Fire outbound webhooks for an event (fire-and-forget) ───
def fire_webhooks(event: str, payload: dict) -> None:
    def _fire():
        with contextlib.suppress(Exception):
            import requests as req_lib
            rows = db.table('webhooks').select('url,secret').eq(
                'is_active', True
            ).execute().data or []
            for wh in rows:
                events_row = wh.get('events') or []
                if event not in events_row and '*' not in events_row:
                    continue
                body = json.dumps({'event': event, 'data': payload, 'ts': datetime.utcnow().isoformat()})
                headers = {'Content-Type': 'application/json'}
                if wh.get('secret'):
                    sig = hmac.new(wh['secret'].encode(), body.encode(), hashlib.sha256).hexdigest()
                    headers['X-AlSaeb-Signature'] = f'sha256={sig}'
                req_lib.post(wh['url'], data=body, headers=headers, timeout=5)

    threading.Thread(target=_fire, daemon=True).start()


# ==================== CSRF Protection ====================
# Require X-Requested-With header on state-changing requests (POST/PUT/PATCH/DELETE)
# Browsers block cross-origin custom headers without CORS preflight approval
CSRF_SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}
CSRF_EXEMPT_PATHS = {'/api/_clientlog', '/api/webhooks/whatsapp', '/webhook/facebook', '/webhook/lead/',
                     '/api/billing/webhooks/stripe', '/api/health', '/api/wa/gateway/',
                     '/api/keepalive', '/api/admin/cleanup',
                     '/api/bot/followups/run', '/api/bot/outreach/run',
                     '/api/escalations/run'}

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


@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    if request.is_secure:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'

    # Disable cache for static files to force browsers to get the latest JS code
    if request.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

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


@app.route('/api/openapi.json')
def openapi_spec():
    """OpenAPI 3.0 spec describing every JSON endpoint (auto-generated)."""
    return jsonify(_build_openapi_spec())


@app.route('/api/docs')
def api_docs():
    """Interactive Swagger UI for the API (served from CDN)."""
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


@app.route('/')
def landing():
    return '''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>AL SAEB CRM</title>
<link rel="icon" type="image/png" href="/static/logo.png" />
<meta name="theme-color" content="#D4A847" />
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&family=IBM+Plex+Sans+Arabic:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
*{margin:0;padding:0;box-sizing:border-box}
:root{--bg:#0a0a0a;--card:#1a1a1a;--text:#e8e8e8;--muted:#888;--footer:#444;--bg-glow1:rgba(212,168,71,0.05);--bg-glow2:rgba(244,201,98,0.03);--card-border:rgba(212,168,71,0.15);--card-border-hover:rgba(212,168,71,0.45)}
[data-theme="light"]{--bg:#f5f5f5;--card:#ffffff;--text:#1a1a1a;--muted:#666;--footer:#999;--bg-glow1:rgba(212,168,71,0.1);--bg-glow2:rgba(244,201,98,0.06);--card-border:rgba(212,168,71,0.18);--card-border-hover:rgba(212,168,71,0.5)}
body{font-family:'IBM Plex Sans Arabic','Inter',sans-serif;background:var(--bg);color:var(--text);min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:1.5rem;background-image:radial-gradient(ellipse at 20% 80%, var(--bg-glow1) 0%, transparent 50%),radial-gradient(ellipse at 80% 20%, var(--bg-glow2) 0%, transparent 50%);transition:background-color .3s,color .3s}
.logo-wrap{width:120px;height:120px;border-radius:24px;background:rgba(255,255,255,0.04);border:1px solid rgba(212,168,71,0.2);display:flex;align-items:center;justify-content:center;margin:0 auto 1.5rem;padding:12px;box-shadow:0 8px 32px rgba(212,168,71,0.15)}
.logo-wrap img{width:100%;height:100%;object-fit:contain;filter:drop-shadow(0 0 12px rgba(212,168,71,0.3))}
h1{font-family:'Inter','IBM Plex Sans Arabic',sans-serif;font-size:2.4rem;font-weight:800;background:linear-gradient(135deg,#F4C962,#D4A847,#A88128);-webkit-background-clip:text;background-clip:text;color:transparent;letter-spacing:3px;margin-bottom:.25rem}
.sub{color:var(--muted);font-size:.9rem;margin-bottom:2.5rem}
.cards{display:grid;grid-template-columns:repeat(2,1fr);gap:1rem;max-width:480px;width:100%}
@media(max-width:480px){.cards{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--card-border);border-radius:14px;padding:1.5rem;text-align:center;text-decoration:none;color:var(--text);transition:all .25s}
.card:hover{border-color:var(--card-border-hover);box-shadow:0 4px 24px rgba(212,168,71,0.15);transform:translateY(-3px)}
.card .icon{font-size:2rem;margin-bottom:.75rem}
.card .title{font-family:'Inter',sans-serif;font-weight:700;font-size:1rem;margin-bottom:.25rem;color:#D4A847}
.card .desc{font-size:.75rem;color:var(--muted)}
.footer{margin-top:3rem;color:var(--footer);font-size:.75rem}
.footer span{color:#D4A847}
.theme-btn{position:fixed;top:1rem;left:1rem;background:rgba(212,168,71,0.12);border:1px solid rgba(212,168,71,0.3);color:#D4A847;width:44px;height:44px;border-radius:12px;font-size:18px;cursor:pointer;backdrop-filter:blur(10px);transition:transform .15s}
.theme-btn:hover{transform:scale(1.08)}
</style>
<script>
(function(){var s=localStorage.getItem('alsaeb_theme')||'dark';document.documentElement.setAttribute('data-theme',s);})();
function toggleTheme(){var c=document.documentElement.getAttribute('data-theme')||'dark';var n=c==='dark'?'light':'dark';document.documentElement.setAttribute('data-theme',n);localStorage.setItem('alsaeb_theme',n);var b=document.getElementById('theme-btn');if(b)b.textContent=n==='dark'?'🌙':'☀️';var m=document.querySelector('meta[name="theme-color"]');if(m)m.setAttribute('content',n==='dark'?'#0a0a0a':'#ffffff');}
document.addEventListener('DOMContentLoaded',function(){var t=document.documentElement.getAttribute('data-theme')||'dark';var b=document.getElementById('theme-btn');if(b)b.textContent=t==='dark'?'🌙':'☀️';});
</script>
</head>
<body>
<button id="theme-btn" class="theme-btn" onclick="toggleTheme()" title="تبديل المظهر">🌙</button>
<div class="logo-wrap"><img src="/static/logo.png" alt="AL SAEB"/></div>
<h1>AL SAEB</h1>
<p class="sub">نظام إدارة العملاء الذكي</p>
<div class="cards">
  <a href="/admin" class="card"><div class="icon">📊</div><div class="title">لوحة التحكم</div><div class="desc">إدارة الفريق والليدز والإعلانات</div></a>
  <a href="/game3d" class="card"><div class="icon">🌐</div><div class="title">العالم ثلاثي الأبعاد</div><div class="desc">المكتب 3D التفاعلي</div></a>
  <a href="/admin#map" class="card"><div class="icon">🗺️</div><div class="title">خريطة المشاريع</div><div class="desc">العقارات والمشاريع على الخريطة</div></a>
</div>
<p class="footer">AL SAEB CRM <span>v1.1.0</span> — Gold Edition</p>
</body>
</html>'''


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

# ملحوظة أمان: /api/debug/stats اتشال — كان مسار عام بيكشف إحصائيات
# المسار كله بدون تسجيل دخول (وكان مكتوب في وصفه "Remove in production").
# لو محتاج نفس البيانات استخدم /api/kpi أو لوحة التحكم.


# ==================== Auth & RBAC Middleware ====================

# ──────────────── Auth + Rate Limit in-memory caches (Perf) ────────────────
# JWT token verification cache: avoids a Supabase HTTP call on every request.
# TTL is short (5 min) so revoked sessions don't linger long.
_token_cache = {}             # token_str -> (user_id, user_obj, expires_at)
_token_cache_lock = threading.Lock()
_TOKEN_CACHE_TTL = 300        # 5 minutes
_TOKEN_CACHE_MAX = 1000

def _verify_token_cached(token):
    """Verify Supabase JWT — uses local cache to avoid network calls per request."""
    if not token:
        return None
    now_ts = time.time()
    with _token_cache_lock:
        entry = _token_cache.get(token)
        if entry and entry[2] > now_ts:
            return entry[0], entry[1]
    try:
        user = supabase.auth.get_user(token)
        result = (user.user.id, user.user)
    except Exception:
        return None
    with _token_cache_lock:
        _token_cache[token] = (result[0], result[1], now_ts + _TOKEN_CACHE_TTL)
        if len(_token_cache) > _TOKEN_CACHE_MAX:
            # Drop expired entries
            stale = [t for t, e in list(_token_cache.items()) if e[2] < now_ts]
            for t in stale:
                _token_cache.pop(t, None)
    return result


# Rate-limit cache: in-memory sliding window (60s)
_rate_cache = {}              # (user_id, endpoint_key) -> [timestamps]
_rate_cache_lock = threading.Lock()

# Per-user response cache (for frequently-polled GET endpoints like /api/me, leaderboard)
_resp_cache = {}              # key -> (payload, expires_at)
_resp_cache_lock = threading.Lock()


def cached_response(ttl=15):
    """Caches the JSON response of a GET endpoint per user for `ttl` seconds.
    Use only for safe (idempotent) endpoints whose data tolerates a small staleness."""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            uid = getattr(request, 'user_id', None) or 'anon'
            cache_key = (uid, request.path, request.query_string.decode('utf-8', 'ignore'))
            now_ts = time.time()
            with _resp_cache_lock:
                entry = _resp_cache.get(cache_key)
                if entry and entry[1] > now_ts:
                    cached_payload, _ = entry
                    # Return a fresh Response so headers can still be modified
                    resp = jsonify(cached_payload[0])
                    resp.status_code = cached_payload[1]
                    return resp
            result = f(*args, **kwargs)
            # Extract data + status from Flask response
            try:
                if isinstance(result, tuple):
                    body_resp, status = result
                else:
                    body_resp, status = result, 200
                payload_json = body_resp.get_json() if hasattr(body_resp, 'get_json') else None
                if payload_json is not None and status < 400:
                    with _resp_cache_lock:
                        _resp_cache[cache_key] = ((payload_json, status), now_ts + ttl)
                        if len(_resp_cache) > 2000:
                            stale = [k for k, e in list(_resp_cache.items()) if e[1] < now_ts]
                            for k in stale:
                                _resp_cache.pop(k, None)
            except Exception:
                pass
            return result
        return decorated
    return decorator


def invalidate_user_cache(user_id):
    """Drop cached responses for a user (call after mutations)."""
    if not user_id:
        return
    with _resp_cache_lock:
        for k in list(_resp_cache.keys()):
            if k[0] == user_id:
                _resp_cache.pop(k, None)


# Lock-check cache so we don't query the DB on every request
_locked_cache = {}  # user_id -> (is_locked, expires_at)
_locked_cache_lock = threading.Lock()
_LOCKED_CACHE_TTL = 30  # 30s — short so unlock takes effect quickly


def _is_user_locked(user_id):
    if not user_id:
        return False
    now_ts = time.time()
    with _locked_cache_lock:
        entry = _locked_cache.get(user_id)
        if entry and entry[1] > now_ts:
            return entry[0]
    try:
        r = db.table('employees').select('is_locked').eq('id', user_id).single().execute()
        locked = bool((r.data or {}).get('is_locked'))
    except Exception:
        locked = False
    with _locked_cache_lock:
        _locked_cache[user_id] = (locked, now_ts + _LOCKED_CACHE_TTL)
    return locked


def _invalidate_lock_cache(user_id):
    with _locked_cache_lock:
        _locked_cache.pop(user_id, None)


def require_auth(f):
    """Verifies the JWT token and attaches user to request context (cached)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return error_response('No token provided', 401)
        result = _verify_token_cached(token)
        if not result:
            return error_response('انتهت صلاحية الجلسة — سجل دخول مرة تانية', 401)
        # Block locked employees from accessing anything except their /api/me
        if _is_user_locked(result[0]):
            return error_response('حسابك مقفول — تواصل مع الأدمن لفتحه', 403)
        request.user_id = result[0]
        request.user = result[1]
        # Update last_seen_at (cheap — only every ~60s to avoid DB hammering)
        global _last_seen_throttle
        try:
            now_ts = time.time()
            last = _last_seen_throttle.get(result[0], 0)
            if now_ts - last > 60:
                _last_seen_throttle[result[0]] = now_ts
                # Fire and forget — non-blocking
                threading.Thread(target=_update_last_seen, args=(result[0],), daemon=True).start()
        except Exception:
            pass
        return f(*args, **kwargs)
    return decorated


_last_seen_throttle = {}

def _update_last_seen(user_id):
    with contextlib.suppress(Exception):
        db.table('employees').update({
            'last_seen_at': datetime.utcnow().isoformat()
        }).eq('id', user_id).execute()


def check_role(roles):
    """Enforces specific roles for access control."""
    def decorator(f):
        @wraps(f)
        @require_auth
        def decorated(*args, **kwargs):
            emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
            if not emp.data or emp.data['role'] not in roles:
                return error_response('غير مصرّح لك بالوصول لهذه الصفحة', 403)
            return f(*args, **kwargs)
        return decorated
    return decorator


def audit_log(action_name, target_type=None):
    """Decorator يسجل أكشنز الأدمن في admin_audit_log. يتطبق بعد @check_role."""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            response = f(*args, **kwargs)
            try:
                target_id = kwargs.get('project_id') or kwargs.get('team_id') \
                    or kwargs.get('comp_id') or kwargs.get('lead_id') \
                    or kwargs.get('user_id') or kwargs.get('app_id') \
                    or kwargs.get('ad_id') or kwargs.get('conv_id')
                db.table('admin_audit_log').insert({
                    'admin_id':    getattr(request, 'user_id', None),
                    'action':      action_name,
                    'target_type': target_type,
                    'target_id':   target_id,
                    'ip_address':  request.headers.get('X-Forwarded-For', request.remote_addr),
                    'user_agent':  request.headers.get('User-Agent', '')[:500],
                    'details': {
                        'method': request.method,
                        'path':   request.path,
                        'body':   (request.get_json(silent=True) or {}),
                    },
                }).execute()
            except Exception:
                pass  # audit failure shouldn't break the request
            return response
        return decorated
    return decorator


# Rate-limit backend selection — 'memory' (per-worker, fast, dev) or 'db' (shared, prod-safe).
# In multi-worker deployments (gunicorn -w N) memory backend allows up to N× the configured
# rate before throttling kicks in. Set RATE_LIMIT_BACKEND=db in production.
RATE_LIMIT_BACKEND = os.getenv('RATE_LIMIT_BACKEND', 'memory').lower()

# Negative cache: if a user/endpoint was throttled in the last 30s, refuse without DB lookup.
_rate_throttle_cache = {}        # (uid, endpoint_key) -> retry_at_ts
_rate_throttle_lock  = threading.Lock()
_RATE_THROTTLE_TTL   = 30


def _rate_limit_db(uid, endpoint_key, max_per_min):
    """Authoritative DB-backed rate-limit via check_rate_limit RPC.
    Returns True if the request is allowed, False if it should be 429'd.
    Fails OPEN (returns True) on DB error to avoid taking the app down with the DB.
    """
    try:
        res = db.rpc('check_rate_limit', {
            'p_employee_id': uid,
            'p_endpoint':    endpoint_key,
            'p_max_per_min': max_per_min,
        }).execute()
        return bool(res.data)
    except Exception as e:
        logger.warning('rate_limit DB check failed (fail-open): %s', e)
        return True


def rate_limit(endpoint_key, max_per_min=60):
    """Sliding-window rate limiter.
    Backend chosen by RATE_LIMIT_BACKEND env var:
      - 'memory' (default): per-worker in-memory; fast but lets up to N× through
                            on a multi-worker deployment.
      - 'db':               authoritative across workers via check_rate_limit RPC.
    """
    def decorator(f):
        @wraps(f)
        @require_auth
        def decorated(*args, **kwargs):
            uid = getattr(request, 'user_id', None)
            if not uid:
                return f(*args, **kwargs)

            if RATE_LIMIT_BACKEND == 'db':
                # Negative-cache: skip DB if recently throttled
                cache_key = (uid, endpoint_key)
                now_ts = time.time()
                with _rate_throttle_lock:
                    retry_at = _rate_throttle_cache.get(cache_key)
                if retry_at and retry_at > now_ts:
                    return error_response('Rate limit exceeded', 429)
                allowed = _rate_limit_db(uid, endpoint_key, max_per_min)
                if not allowed:
                    with _rate_throttle_lock:
                        _rate_throttle_cache[cache_key] = now_ts + _RATE_THROTTLE_TTL
                        # Light GC
                        if len(_rate_throttle_cache) > 5000:
                            for k, v in list(_rate_throttle_cache.items()):
                                if v < now_ts:
                                    _rate_throttle_cache.pop(k, None)
                    return error_response('Rate limit exceeded', 429)
                return f(*args, **kwargs)

            # Default: per-worker in-memory sliding window (no DB call per request).
            now_ts = time.time()
            key = (uid, endpoint_key)
            with _rate_cache_lock:
                hits = _rate_cache.get(key, [])
                hits = [t for t in hits if t > now_ts - 60]
                if len(hits) >= max_per_min:
                    return error_response('Rate limit exceeded', 429)
                hits.append(now_ts)
                _rate_cache[key] = hits
                # Light cleanup
                if len(_rate_cache) > 5000:
                    cutoff = now_ts - 60
                    for k in list(_rate_cache.keys()):
                        if not _rate_cache[k] or _rate_cache[k][-1] < cutoff:
                            _rate_cache.pop(k, None)
            return f(*args, **kwargs)
        return decorated
    return decorator


# ==================== Common Response Helpers ====================

def success_response(data, message="Success", status=200):
    return jsonify({
        'status': 'success',
        'message': message,
        'data': data,
        'timestamp': datetime.utcnow().isoformat()
    }), status

def error_response(message, status=400):
    return jsonify({
        'status': 'error',
        'message': message,
        'timestamp': datetime.utcnow().isoformat()
    }), status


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

    # Extract details
    error_msg = str(e)
    error_stack = traceback.format_exc()
    endpoint = request.path
    method = request.method
    user_id = getattr(request, 'user_id', None)
    ip_address = request.headers.get('X-Forwarded-For', request.remote_addr)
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
            with contextlib.suppress(Exception):
                proj = db.table('projects').select('name').eq(
                    'id', project_id
                ).single().execute()
                if proj.data:
                    project_name = proj.data.get('name') or ''
        text = text.replace('{{project}}', project_name or 'مشروعنا')

    if '{{agent}}' in text:
        agent_name = ''
        with contextlib.suppress(Exception):
            user = getattr(request, 'user', None)
            if isinstance(user, dict):
                agent_name = user.get('name') or user.get('full_name') or ''
        text = text.replace('{{agent}}', agent_name or 'فريق المبيعات')

    return text


# ==================== XP Configuration ====================

XP_CONFIG = {
    'whatsapp_sent':     {'xp': 10,  'coins': 0},
    'whatsapp_received': {'xp': 50,  'coins': 0},
    'call_made':         {'xp': 15,  'coins': 0},
    'call_received':     {'xp': 30,  'coins': 0},
    'meeting_booked':    {'xp': 200, 'coins': 20},
    'deal_closed':       {'xp': 500, 'coins': 50},
    'note_added':        {'xp': 5,   'coins': 0},
    'lead_upgraded':     {'xp': 25,  'coins': 5},
    'ai_hint_used':      {'xp': 2,   'coins': 0},
}


def get_power_hour_multiplier():
    """Check all active Power Hours / CEO Visits and return the highest XP multiplier (or 1.0)."""
    try:
        now = datetime.utcnow().isoformat()
        res = db.table('power_hours').select('multiplier, type') \
            .eq('is_active', True).gte('ends_at', now).execute()
        if res.data:
            return max(float(r.get('multiplier', 1)) for r in res.data)
    except Exception:
        pass
    return 1.0


SKILL_EFFECT_FOR_ACTION = {
    'call_made':     'call_xp_mult',
    'deal_closed':   'deal_xp_mult',
    'whatsapp_sent': 'message_xp_mult',
}


def get_skill_xp_multiplier(employee_id, action):
    """XP multiplier from unlocked skills for an action (1.0 if none)."""
    effect_key = SKILL_EFFECT_FOR_ACTION.get(action)
    if not effect_key or not employee_id:
        return 1.0
    try:
        rows = db.table('employee_skills').select(
            'skill_nodes(effect)'
        ).eq('employee_id', employee_id).execute()
        best = 1.0
        for r in (rows.data or []):
            node = r.get('skill_nodes') or {}
            eff = (node.get('effect') if isinstance(node, dict) else None) or {}
            val = eff.get(effect_key)
            if val:
                best = max(best, float(val))
        return best
    except Exception:
        return 1.0


# ==================== LEADS ENDPOINTS ====================

@app.route('/api/leads', methods=['GET'])
@require_auth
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
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))

        # تحقق من الدور — الأدمن والمانيجر يشوفوا كل الليدز
        emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = emp.data and emp.data.get('role') in ('admin', 'manager')

        query = db.table('leads').select(
            '*, projects(name, slug)', count='exact'
        ).eq('is_active', True)

        if not is_admin:
            query = query.eq('assigned_to', request.user_id)
        elif assigned_to:
            query = query.eq('assigned_to', assigned_to)

        if status:
            query = query.eq('status', status)
        # ── تبويبات Pixxi: نشط / صفقة / مخزن ──
        group = request.args.get('group')
        if group == 'active':
            query = query.not_.in_('status', ['closed_won', 'closed_lost', 'rejected'])
        elif group == 'deal':
            query = query.eq('status', 'closed_won')
        elif group == 'pool' and is_admin:
            query = query.is_('assigned_to', 'null')
        if quality:
            query = query.eq('quality', quality)
        if project_id:
            query = query.eq('project_id', project_id)
        if ad_campaign_id:
            query = query.eq('ad_campaign_id', ad_campaign_id)
        if source:
            query = query.eq('source', source)
        # ── فلاتر Pixxi الإضافية ──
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
            or_parts = [
                f"name.ilike.%{search}%",
                f"phone.ilike.%{search}%",
                f"email.ilike.%{search}%",
                f"ai_summary.ilike.%{search}%",
            ]
            # بحث بالمطوّر (developer) واسم الحملة (campaign)
            try:
                proj_res = db.table('projects').select('id').ilike('name', f'%{search}%').execute()
                proj_ids = [p['id'] for p in (proj_res.data or [])]
                if proj_ids:
                    or_parts.append(f"project_id.in.({','.join(proj_ids)})")
            except Exception:
                pass
            try:
                camp_res = db.table('ad_campaigns').select('id').ilike('name', f'%{search}%').execute()
                camp_ids = [c['id'] for c in (camp_res.data or [])]
                if camp_ids:
                    or_parts.append(f"ad_campaign_id.in.({','.join(camp_ids)})")
            except Exception:
                pass
            try:
                emp_res = db.table('employees').select('id').ilike('full_name', f'%{search}%').execute()
                emp_ids = [e['id'] for e in (emp_res.data or [])]
                if emp_ids:
                    or_parts.append(f"assigned_to.in.({','.join(emp_ids)})")
            except Exception:
                pass
            query = query.or_(",".join(or_parts))

        query = query.order('created_at', desc=True)
        query = query.range((page - 1) * per_page, page * per_page - 1)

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
            pass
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
        return False


@app.route('/api/leads/<lead_id>', methods=['GET'])
@require_auth
def get_lead(lead_id):
    """تفاصيل ليد واحد مع تاريخ التواصل"""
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
        pass
    try:
        messages = db.table('whatsapp_messages').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(50).execute()
        messages_data = messages.data or []
    except Exception:
        pass

    # ── الملاحظات (lead_notes) عشان تظهر في التايملاين ──
    notes_data = []
    with contextlib.suppress(Exception):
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
    with contextlib.suppress(Exception):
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
    with contextlib.suppress(Exception):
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

    return jsonify({
        'lead': lead.data,
        'actions': actions_data,
        'messages': messages_data,
        'notes': notes_data,
        'handlers': handlers,
        'assigned_name': assigned_name,
    })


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
            if role not in ('admin', 'manager') and not _partner_can_access_lead(lead_id, request.user_id, owner.data.get('assigned_to')):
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
        pass


def notify_lead_assigned(employee_id, lead_name=None, lead_phone=None, lead_id=None):
    """🔔 إشعار للموظف لما يتعين له ليد: صف في activity_feed (بيوصل لحظياً
    عبر Realtime + جرس التطبيق) + Web Push حقيقي بيرن حتى والتطبيق مقفول."""
    if not employee_id:
        return
    label = lead_name or lead_phone or 'ليد جديد'
    with contextlib.suppress(Exception):
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type':  'lead_assigned',
            'title':       f'📋 ليد جديد اتعين ليك: {label}',
            'message':     lead_phone or '',
            'icon':        '📋',
            'is_public':   False,
            'metadata':    {'lead_id': lead_id},
        }).execute()
    with contextlib.suppress(Exception):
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
            if role not in ('admin', 'manager'):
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
            authorized = (emp.data or {}).get('role') == 'admin'
        except Exception:
            authorized = False
    if not authorized:
        return error_response('forbidden', 403)

    try:
        now_iso = datetime.utcnow().isoformat()
        expired = db.table('leads').select(
            'id, name, assigned_to, followup_set_at, followup_deadline'
        ).lt('followup_deadline', now_iso).neq('assigned_to', None).limit(200).execute()

        reassigned, cleared = [], 0
        agents_res = db.table('employees').select('id, full_name').eq(
            'role', 'sales_agent').eq('is_active', True).execute()
        agents = agents_res.data or []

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

            if acted:
                db.table('leads').update({
                    'followup_deadline': None, 'followup_set_at': None,
                }).eq('id', ld['id']).execute()
                cleared += 1
                continue

            # اختار موظف تاني (أقل واحد عنده ليدز مفتوحة)
            candidates = [a for a in agents if a['id'] != old_emp]
            if not candidates:
                continue
            try:
                open_leads = db.table('leads').select('assigned_to').in_(
                    'assigned_to', [a['id'] for a in candidates]).not_.in_(
                    'status', ['closed_won', 'closed_lost']).execute()
                load = {}
                for r in (open_leads.data or []):
                    load[r['assigned_to']] = load.get(r['assigned_to'], 0) + 1
                candidates.sort(key=lambda a: load.get(a['id'], 0))
            except Exception:
                pass
            new_agent = candidates[0]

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
            with contextlib.suppress(Exception):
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

        return success_response({'reassigned': reassigned, 'timers_cleared': cleared},
                                f'سحب {len(reassigned)} وليد، ألغى {cleared} مؤقّت (فيه أكشن)')
    except Exception as e:
        return error_response(f'Sweep Error: {str(e)}', 500)


@app.route('/api/leads', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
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
            'assigned_to': ((body.get('assigned_to') or request.user_id) if (db.table('employees').select('role').eq('id', request.user_id).single().execute().data or {}).get('role') in ('admin', 'manager') else request.user_id),
            'source': body.get('source') or 'manual',
            'quality': body.get('quality', 'unknown'),
            'ad_campaign_id': body.get('ad_campaign_id') or None,
            'developer': body.get('developer') or None,
            'offplan_project_id': body.get('offplan_project_id') or None,
            'utm_source': body.get('utm_source') or None,
            'utm_medium': body.get('utm_medium') or None,
            'utm_campaign': body.get('utm_campaign') or None,
            'developer': body.get('developer') or None,
        }
        result = db.table('leads').insert(row).execute()
        new_lead = (result.data or [{}])[0]
        if new_lead.get('assigned_to'):
            notify_lead_assigned(new_lead['assigned_to'], new_lead.get('name'), new_lead.get('phone'), new_lead.get('id'))
        if result.data:
            # Trigger ML scoring in background thread
            threading.Thread(target=score_lead_ml, args=(result.data[0]['id'],), daemon=True).start()
        return success_response(result.data[0] if result.data else {}, 'تم إنشاء الليد ✅', 201)
    except Exception as e:
        return error_response(f"Lead Create Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>', methods=['PATCH'])
@require_auth
@audit_log('lead_update', target_type='lead')
def admin_update_lead(lead_id):
    """تحديث بيانات ليد (أدمن/مانيجر/إيجنت)."""
    try:
        body = request.get_json() or {}
        allowed = [
            'name', 'phone', 'email', 'source', 'status', 'assigned_to',
            'budget', 'preferred_location', 'property_type', 'notes', 'developer', 'utm_campaign', 'offplan_project_id'
        ]
        updates = {k: body[k] for k in allowed if k in body}
        if not updates:
            return error_response('لا توجد بيانات للتحديث', 400)

        if 'phone' in updates and updates['phone']:
            import re
            updates['phone_clean'] = re.sub(r'\D', '', updates['phone'])

        # هل الموظف المسؤول بيتغير؟ (عشان نرنّ عليه بعد الحفظ)
        newly_assigned = None
        if updates.get('assigned_to'):
            with contextlib.suppress(Exception):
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
            pass  # التسجيل اختياري — مايكسرش التحديث نفسه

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
            with contextlib.suppress(Exception):
                db.table(tbl).delete().eq('lead_id', lead_id).execute()

        db.table('leads').delete().eq('id', lead_id).execute()
        return success_response(None, 'تم حذف الليد بنجاح')
    except Exception as e:
        return error_response(f"Lead Delete Error: {str(e)}", 500)


@app.route('/api/leads/delete-multiple', methods=['POST'])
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
            with contextlib.suppress(Exception):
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
    def _to_phone(v):
        if v is None or isinstance(v, (_dt, _date)):
            return ''
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        s = str(v).translate(_ar_digits)
        for p in re.split(r'[\/,|؛;\n]+', s):
            d = re.sub(r'\D', '', p)
            if 8 <= len(d) <= 15:
                return _add_cc(d)
        d = re.sub(r'\D', '', s)
        return _add_cc(d) if 8 <= len(d) <= 15 else ''

    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
    except Exception as e:
        return error_response(f'تعذّر فتح الملف: {str(e)}', 400)

    created = 0; skipped = 0; duplicates = 0; updated = 0; errors = []; sheets_report = []; seen_phones = set()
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
                            with contextlib.suppress(Exception):
                                db.table('leads').update(_upd).eq('id', ex.data[0]['id']).execute()
                                updated += 1
                        seen_phones.add(phone_clean); duplicates += 1; continue
                except Exception:
                    pass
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
            lead_row = {k: v for k, v in lead_row.items() if v is not None}
            try:
                db.table('leads').insert(lead_row).execute()
                created += 1; sheet_created += 1
                if phone_clean: seen_phones.add(phone_clean)
            except Exception as e:
                if len(errors) < 10: errors.append(f'{sheet_name} صف {row_idx}: {str(e)[:80]}')
        sheets_report.append(f'{sheet_name}: {sheet_created} ليد')

    wb.close()
    msg = f'تم استيراد {created} ليد من {total_sheets} شيت'
    if updated: msg += f'، حُدّث {updated}'
    if duplicates: msg += f'، {duplicates} مكرر'
    if skipped: msg += f'، {skipped} صف فاضي'
    if errors: msg += f'، {len(errors)} خطأ'
    return success_response({'created': created, 'updated': updated, 'duplicates': duplicates, 'skipped': skipped,
                             'errors': errors[:10], 'sheets': sheets_report}, msg)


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
        with contextlib.suppress(Exception):
            notify_lead_assigned(employee_id, f'{assigned} ليد', None, None)
        return success_response({'assigned': assigned, 'from': start, 'to': end},
                                f'تم تخصيص {assigned} ليد للموظف')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/leads/my-transfer', methods=['POST'])
@require_auth
def my_transfer_leads():
    """الموظف يحوّل ليدزه لزميل أو يرجّعها للمخزن. الأدمن/المانيجر على أي ليدز."""
    data = request.json or {}
    lead_ids = data.get('lead_ids') or []
    target = data.get('target') or None
    if not lead_ids:
        return error_response('محدّدش أي ليد', 400)
    try:
        _e = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        is_admin = (_e.data or {}).get('role') in ('admin', 'manager')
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
        with contextlib.suppress(Exception):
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
            })
        # إلغاء التخصيص دفعات
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            db.table('leads').update({'assigned_to': None, 'assigned_at': None}).in_('id', chunk).execute()
        # تسجيل السجل
        with contextlib.suppress(Exception):
            db.table('lead_return_log').insert(log_rows).execute()
        # إشعار كل موظف اترجعت ليدزه + كام مرة اترجع إجمالاً
        for emp_id, cnt in affected.items():
            total_ret = cnt
            with contextlib.suppress(Exception):
                rc = db.table('lead_return_log').select('id', count='exact').eq('employee_id', emp_id).execute()
                total_ret = rc.count or cnt
            with contextlib.suppress(Exception):
                db.table('activity_feed').insert({
                    'employee_id': emp_id, 'event_type': 'lead_returned',
                    'title': f'↩️ اترجع منك {cnt} ليد للسيستم',
                    'message': f'إجمالي مرات الإرجاع: {total_ret}' + (f' · السبب: {reason}' if reason else ''),
                    'icon': '↩️', 'is_public': False, 'metadata': {'count': cnt, 'total_returns': total_ret},
                }).execute()
            with contextlib.suppress(Exception):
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
@audit_log('bulk_assign', target_type='lead')
def bulk_assign_leads():
    """
    توزيع الليدز بسرعة الصاروخ باستخدام Database-side logic (RPC).
    هنا بنستخدم الـ Stored Procedure اللي عملناه في Postgres.
    """
    try:
        data = request.json or {}
        project_id = data.get('project_id')
        limit = data.get('limit', 1000) # الافتراضي توزيع 1000 ليد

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
@audit_log('ml_model_train')
def train_ml_model():
    """تدريب موديل الـ ML على بيانات الليدز الفائزة والخاسرة"""
    try:
        # Fetch all closed won and closed lost leads
        leads_res = db.table('leads').select('*').or_('status.eq.closed_won,status.eq.closed_lost').execute()
        leads = leads_res.data or []

        if len(leads) < 4:
            return error_response('عدد الليدز المغلقة (فوز أو خسارة) غير كافي لتدريب الموديل (يحتاج 4 على الأقل)', 400)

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
            target = 1 if lead['status'] == 'closed_won' else 0
            y.append(target)

        # Train model
        classifier = ml_scoring.LogisticRegressionClassifier()
        body = request.get_json(silent=True) or {}
        epochs = int(body.get('epochs', 1000))
        lr = float(body.get('lr', 0.05))

        metrics = classifier.train(X, y, epochs=epochs, lr=lr)
        if "error" in metrics:
            return error_response(metrics["error"], 400)

        model_data = classifier.to_json(metrics["means"], metrics["stds"])
        model_data["accuracy"] = metrics["accuracy"]
        model_data["precision"] = metrics["precision"]
        model_data["recall"] = metrics["recall"]
        model_data["f1_score"] = metrics["f1_score"]
        model_data["samples"] = metrics["samples"]
        model_data["trained_at"] = metrics["trained_at"]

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

        return success_response(metrics, 'تم تدريب وتحديث موديل تقييم الليدز بنجاح ✅')
    except Exception as e:
        logger.exception("Failed to train ML model: %s", e)
        return error_response(f"Training Error: {str(e)}", 500)


@app.route('/api/admin/ml/status', methods=['GET'])
@check_role(['admin'])
def get_ml_model_status():
    """جيب حالة وإحصائيات موديل الـ ML الحالي"""
    try:
        res = db.table('store_items').select('effect').eq('item_type', 'system_config').eq('name', 'ml_model_weights').execute()
        if res.data and res.data[0].get('effect'):
            model_data = res.data[0]['effect']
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


@app.route('/api/actions/call', methods=['POST'])
@rate_limit('call_log', max_per_min=60)
def log_call():
    """تسجيل مكالمة (+ XP)"""
    data = request.json or {}
    lead_id = data.get('lead_id')
    duration = data.get('duration_seconds', 0)
    notes = data.get('notes')
    outcome = data.get('outcome')  # answered, no_answer, voicemail, callback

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

        # Trigger ML scoring in background thread
        if lead_id:
            threading.Thread(target=score_lead_ml, args=(lead_id,), daemon=True).start()
    except Exception:
        pass

    _public_feed(request.user_id, 'call_made', 'عمل مكالمة', '📞', lead_id)
    return jsonify({'success': True, 'xp_earned': xp_config['xp']})


@app.route('/api/actions/close-deal', methods=['POST'])
@rate_limit('close_deal', max_per_min=20)
def close_deal():
    """إغلاق صفقة 🎉 (+ XP كبير + عملات)"""
    data = request.json or {}
    lead_id = data.get('lead_id')
    deal_value = data.get('deal_value', 0)
    notes = data.get('notes')

    # حدّث حالة الليد (لو في lead_id)
    if lead_id:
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
    with contextlib.suppress(Exception):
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


# ==================== QUESTS ENDPOINTS ====================

@app.route('/api/quests', methods=['GET'])
@require_auth
def get_quests():
    """جيب المهمات الحالية"""
    status = request.args.get('status', 'pending')
    try:
        result = db.table('quests').select(
            '*, leads(name, phone, projects(name))'
        ).eq('employee_id', request.user_id).eq('status', status).order(
            'priority', desc=True
        ).order('due_at').execute()
        return jsonify({'quests': result.data})
    except Exception:
        try:
            result = db.table('quests').select('*').eq('employee_id', request.user_id).execute()
            return jsonify({'quests': result.data or []})
        except Exception:
            return jsonify({'quests': []})


@app.route('/api/quests', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_quest():
    """إضافة مهمة يدوية للموظف الحالي."""
    try:
        body = request.get_json() or {}
        title = (body.get('title') or '').strip()
        if not title:
            return error_response('عنوان المهمة مطلوب', 400)
        row = {
            'employee_id': request.user_id,
            'title': title[:200],
            'description': (body.get('description') or '').strip() or None,
            'status': 'pending',
            'quest_type': 'custom',
            'lead_id': body.get('lead_id'),
            'due_at': body.get('due_at'),
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('quests').insert(row).execute()
        return success_response({'quest': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/quests/<quest_id>', methods=['DELETE'])
@require_auth
def delete_quest(quest_id):
    """حذف مهمة — الموظف يحذف مهامه هو بس."""
    try:
        db.table('quests').delete().eq('id', quest_id).eq('employee_id', request.user_id).execute()
        return success_response({}, 'تم حذف المهمة')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/quests/<quest_id>/complete', methods=['POST'])
@require_auth
def complete_quest(quest_id):
    """إكمال مهمة"""
    try:
        quest = db.table('quests').select('*').eq(
            'id', quest_id
        ).eq('employee_id', request.user_id).single().execute()
    except Exception:
        return error_response('المهمة غير موجودة', 404)

    if not quest.data:
        return jsonify({'error': 'Quest not found'}), 404

    if quest.data['status'] == 'completed':
        return jsonify({'error': 'Quest already completed'}), 400

    # حدّث المهمة
    db.table('quests').update({
        'status': 'completed',
        'completed_at': datetime.utcnow().isoformat()
    }).eq('id', quest_id).execute()

    # 🎮 أدي المكافأة
    xp = quest.data['xp_reward']
    coins = quest.data['coin_reward']
    multiplier = float(quest.data.get('bonus_multiplier', 1.0))

    final_xp = int(xp * multiplier)
    final_coins = int(coins * multiplier)

    db.rpc('award_xp_and_coins', {
        'p_employee_id': request.user_id,
        'p_xp': final_xp,
        'p_coins': final_coins,
        'p_reason': f'إكمال مهمة: {quest.data["title"]}',
        'p_ref_type': 'quest',
        'p_ref_id': quest_id,
    }).execute()

    return jsonify({
        'success': True,
        'xp_earned': final_xp,
        'coins_earned': final_coins
    })


# ==================== LEADERBOARD ====================

@app.route('/api/leaderboard', methods=['GET'])
@require_auth
@cached_response(ttl=30)
def get_leaderboard():
    """لوحة الشرف (مخزن مؤقتاً 30 ثانية)"""
    period = request.args.get('period', 'weekly')

    try:
        result = db.table('leaderboard').select(
            '*, employees(full_name, avatar_url, level, team)'
        ).order('rank').limit(20).execute()
        board = result.data or []
    except Exception:
        # Fallback: build leaderboard from employees table
        emps = db.table('employees').select(
            'id, full_name, avatar_url, level, team, total_xp'
        ).eq('is_active', True).order('total_xp', desc=True).limit(20).execute()
        board = []
        for i, e in enumerate(emps.data or [], 1):
            board.append({
                'rank': i,
                'employee_id': e['id'],
                'score': e.get('total_xp', 0),
                'total_xp': e.get('total_xp', 0),
                'deals_closed': e.get('total_deals', 0),
                'employees': {
                    'full_name': e['full_name'],
                    'avatar_url': e.get('avatar_url'),
                    'level': e.get('level', 1),
                    'team': e.get('team')
                }
            })

    return jsonify({'leaderboard': board, 'period': period})


# ==================== STAMINA ====================

@app.route('/api/stamina', methods=['GET'])
@require_auth
def get_stamina():
    """Get current stamina for the logged-in user."""
    try:
        res = db.table('employees').select('stamina, max_stamina').eq('id', request.user_id).single().execute()
        return success_response({'stamina': res.data.get('stamina', 100), 'max_stamina': res.data.get('max_stamina', 100)})
    except Exception:
        return success_response({'stamina': 100, 'max_stamina': 100})


@app.route('/api/stamina/drain', methods=['POST'])
@require_auth
def drain_stamina():
    """Drain stamina when performing CRM actions."""
    data = request.get_json(silent=True) or {}
    amount = int(data.get('amount', 5))
    try:
        res = db.rpc('drain_stamina', {'p_employee_id': request.user_id, 'p_amount': amount}).execute()
        result = res.data
        if isinstance(result, list):
            result = result[0] if result else {}
        if not result.get('ok'):
            return error_response(result.get('error', 'stamina drain failed'), 400)
        return success_response(result)
    except Exception:
        # RPC not available — track client-side only
        return success_response({'ok': True, 'stamina': max(0, 100 - amount), 'drained': amount})


@app.route('/api/stamina/regen', methods=['POST'])
@require_auth
def regen_stamina():
    """Regenerate stamina (e.g. in break room)."""
    data = request.get_json(silent=True) or {}
    amount = int(data.get('amount', 10))
    try:
        res = db.rpc('regen_stamina', {'p_employee_id': request.user_id, 'p_amount': amount}).execute()
        result = res.data
        if isinstance(result, list):
            result = result[0] if result else {}
        return success_response(result)
    except Exception:
        return success_response({'ok': True, 'stamina': 100, 'regen': amount})


# ==================== POSITIONS (Game) ====================

@app.route('/api/positions', methods=['GET'])
@require_auth
def get_positions():
    """Get all online player positions for multiplayer."""
    try:
        from datetime import datetime, timedelta
        cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        res = db.table('positions').select('user_id, x, y, direction, scene, updated_at').gte('updated_at', cutoff).execute()
        players = []
        for p in (res.data or []):
            try:
                emp = db.table('employees').select('full_name, level, title, avatar_color, status').eq('id', p['user_id']).single().execute()
                p['employee'] = emp.data
            except Exception:
                p['employee'] = {}
            players.append(p)
        return success_response({'players': players})
    except Exception:
        # Table doesn't exist yet — return empty
        return success_response({'players': []})


@app.route('/api/positions/update', methods=['POST'])
@require_auth
def update_position():
    """Update player position in the game world."""
    data = request.get_json(silent=True) or {}
    x = int(data.get('x', 640))
    y = int(data.get('y', 860))
    direction = data.get('direction', 'down')
    try:
        db.rpc('update_position', {'p_user_id': request.user_id, 'p_x': x, 'p_y': y, 'p_direction': direction}).execute()
        return success_response({'ok': True})
    except Exception:
        # RPC/table not available — silently succeed
        return success_response({'ok': True})


# ==================== WORLD MINIGAMES & NPC CHAT ====================

@app.route('/api/game/minigame', methods=['POST'])
@rate_limit('world_minigame', max_per_min=20)
def world_minigame_reward():
    """مكافأة XP حقيقية للألعاب المصغّرة في العالم (سلة/دارتس).
    score = نقاط اللعبة (تُقصّ لمنع الغش)، XP عبر award_xp_and_coins."""
    data = request.get_json(silent=True) or {}
    game = str(data.get('game', 'minigame'))[:32]
    score = int(data.get('score', 0))
    score = max(0, min(score, 60))                 # cap to stop client tampering
    xp = min(40, score * 2)                          # 2 XP per point, max 40
    coins = xp // 4
    try:
        mult = get_power_hour_multiplier()
        xp = int(xp * mult)
        coins = int(coins * mult)
        if xp > 0:
            db.rpc('award_xp_and_coins', {
                'p_employee_id': request.user_id,
                'p_xp': xp,
                'p_coins': coins,
                'p_reason': f'لعبة مصغّرة - {game}',
                'p_ref_type': 'action',
            }).execute()
            db.table('actions_log').insert({
                'employee_id': request.user_id,
                'action': 'minigame',
                'xp_earned': xp,
                'coins_earned': coins,
                'details': {'game': game, 'score': score},
            }).execute()
    except Exception:
        pass
    return success_response({'xp': xp, 'coins': coins, 'score': score}, f'+{xp} XP')


# Sales-coach personas for the in-world NPC colleagues.
_NPC_PERSONAS = {
    'يوسف':  'أنت يوسف، مندوب مبيعات نجم في شركة الصاعب العقارية. أسلوبك حماسي وعملي وبتدّي نصايح بيع سريعة.',
    'سارة':  'أنتِ سارة، مدرّبة المبيعات في شركة الصاعب. أسلوبك داعم وبتركّزي على تطوير مهارات المندوب الجديد.',
    'خالد':  'أنت خالد، مسؤول أتمتة المحادثات والواتساب في شركة الصاعب. بتدّي نصايح تقنية عن متابعة الليدز.',
}


@app.route('/api/game/npc-chat', methods=['POST'])
@rate_limit('npc_chat', max_per_min=20)
def world_npc_chat():
    """ردّ ذكاء اصطناعي حقيقي من زميل داخل العالم (بشخصية مبيعات).
    يسقط تلقائياً لردّ ثابت لو مفيش مفتاح AI."""
    data = request.get_json(silent=True) or {}
    npc = str(data.get('npc', 'يوسف'))[:32]
    message = str(data.get('message', ''))[:500].strip()
    persona = _NPC_PERSONAS.get(npc, _NPC_PERSONAS['يوسف'])

    if not message:
        return success_response({'reply': 'قول لي إزاي أقدر أساعدك في المبيعات النهاردة؟'})

    prompt = (
        f"{persona}\n\n"
        "إنت بتتكلم مع مندوب مبيعات جوّه لعبة CRM. ردّ بالعامية المصرية، "
        "بإيجاز (جملة أو جملتين)، ومحفّز وعملي. ماتكتبش مقدمات.\n\n"
        f"رسالة المندوب: {message}\n\nردّك:"
    )
    try:
        reply = ai_client.generate_text(prompt, max_tokens=160)
        reply = (reply or '').strip()
    except Exception:
        reply = ''

    if not reply:
        # fallback ثابت متنوّع
        import random
        fallback = [
            'ركّز على متابعة ليدز الواتساب أولاً بأول، السرعة بتقفل صفقات.',
            'كل مكالمة فرصة — حضّر سؤالك الأول كويس وهتلاقي الباقي بيمشي.',
            'بلاش تستنى العميل يرجعلك، إنت ابدأ المتابعة وخلي المبادرة في إيدك.',
            'سجّل كل تفاعل في الـ CRM، البيانات دي هي اللي بتكسبك الصفقة الجاية.',
        ]
        reply = random.choice(fallback)

    return success_response({'reply': reply, 'npc': npc})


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


# ==================== BADGES (Server-side) ====================

@app.route('/api/badges', methods=['GET'])
@require_auth
def get_badges():
    """Get all badges with user's earned status."""
    try:
        all_badges = db.table('badges').select('*').execute()
        earned = db.table('user_badges').select('badge_id, earned_at').eq('user_id', request.user_id).execute()
        earned_map = {b['badge_id']: b['earned_at'] for b in (earned.data or [])}
        badges = []
        for b in (all_badges.data or []):
            b['earned'] = b['id'] in earned_map
            b['earned_at'] = earned_map.get(b['id'])
            badges.append(b)
        return success_response({'badges': badges})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/badges/check', methods=['POST'])
@require_auth
def check_badges():
    """Check and award any newly earned badges for the user."""
    try:
        # Get user stats
        emp = db.table('employees').select('*').eq('id', request.user_id).single().execute()
        emp_data = emp.data or {}

        # Get today's activities
        from datetime import datetime
        today = datetime.utcnow().strftime('%Y-%m-%d')
        activities = db.table('actions_log').select('*').eq('employee_id', request.user_id).gte('created_at', today).execute()
        acts = activities.data or []

        # Get already earned
        earned = db.table('user_badges').select('badge_id').eq('user_id', request.user_id).execute()
        earned_ids = {b['badge_id'] for b in (earned.data or [])}

        # Get all badges
        all_badges = db.table('badges').select('*').execute()
        newly_earned = []

        for badge in (all_badges.data or []):
            if badge['id'] in earned_ids:
                continue
            criteria = badge.get('criteria', {})
            btype = criteria.get('type', '')

            awarded = False
            if btype == 'deals_closed' and (emp_data.get('total_deals', 0) >= criteria.get('count', 1)):
                awarded = True
            elif btype == 'daily_calls':
                call_count = sum(1 for a in acts if a.get('action') in ('call_made',))
                if call_count >= criteria.get('count', 100):
                    awarded = True
            elif btype == 'streak':
                awarded = False  # Client-tracked
            elif btype == 'early_login':
                hour = datetime.utcnow().hour
                if hour < criteria.get('hour', 7):
                    awarded = True
            elif btype == 'late_work':
                hour = datetime.utcnow().hour
                if hour >= criteria.get('hour', 22):
                    awarded = True

            if awarded:
                with contextlib.suppress(Exception):
                    db.rpc('award_badge', {'p_user_id': request.user_id, 'p_badge_name': badge['name']}).execute()
                newly_earned.append(badge)

        return success_response({'newly_earned': newly_earned, 'count': len(newly_earned)})
    except Exception:
        # badges/user_badges tables may not exist yet
        return success_response({'newly_earned': [], 'count': 0})


# ==================== STORE ====================

@app.route('/api/store', methods=['GET'])
@require_auth
def get_store():
    """عرض منتجات المتجر"""
    try:
        emp = db.table('employees').select('level, syb_coins').eq(
            'id', request.user_id
        ).single().execute()
        coins = emp.data.get('syb_coins', 0)
        level = emp.data.get('level', 1)
    except Exception:
        coins, level = 0, 1

    try:
        items = db.table('store_items').select('*').eq(
            'is_available', True
        ).execute()
        for item in (items.data or []):
            item['can_afford'] = coins >= item.get('coin_price', 0)
            item['level_met'] = level >= item.get('level_required', 0)
            item['can_buy'] = item['can_afford'] and item['level_met']
        return jsonify({'items': items.data or [], 'my_coins': coins, 'my_level': level})
    except Exception:
        return jsonify({'items': [], 'my_coins': coins, 'my_level': level})


@app.route('/api/store/buy', methods=['POST'])
@require_auth
def buy_item():
    """شراء منتج من المتجر"""
    data = request.json or {}
    item_id = data.get('item_id')
    try:
        result = db.rpc('purchase_store_item', {
            'p_employee_id': request.user_id,
            'p_item_id': item_id
        }).execute()

        if result.data and result.data.get('error'):
            return jsonify({'error': result.data['error']}), 400

        return jsonify(result.data)
    except Exception as e:
        return error_response(f'خطأ في الشراء: {str(e)}', 500)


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
        pass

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
        pass

    # جيب عدد المهمات المعلقة
    pending_count = 0
    try:
        pending_quests = db.table('quests').select(
            'id', count='exact'
        ).eq('employee_id', request.user_id).eq('status', 'pending').execute()
        pending_count = pending_quests.count
    except Exception:
        pass

    return jsonify({
        'employee': emp.data,
        'active_purchases': purchases_data,
        'pending_quests': pending_count
    })


@app.route('/api/me/push-token', methods=['POST'])
@require_auth
def register_push_token():
    body = request.get_json() or {}
    tok = (body.get('token') or '').strip()
    if not tok:
        return error_response('token required', 400)
    plat = body.get('platform', 'android')
    with contextlib.suppress(Exception):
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
        return jsonify({'documents': rows})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/documents', methods=['POST'])
@require_auth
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
            file_info = storage_local.save_file(f, category='documents')
            record = {
                'title': title[:200],
                'description': (request.form.get('description') or '')[:1000] or None,
                'file_url': file_info['file_url'],
                'file_name': file_info['file_name'],
                'file_size': file_info['file_size'],
                'mime_type': file_info['mime_type'],
                'entity_type': entity_type,
                'entity_id': request.form.get('entity_id'),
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
            record = {
                'title': body['title'][:200],
                'description': (body.get('description') or '')[:1000] or None,
                'file_url': body['file_url'],
                'file_name': body['file_name'][:255],
                'file_size': body.get('file_size'),
                'mime_type': (body.get('mime_type') or '')[:100] or None,
                'entity_type': body['entity_type'],
                'entity_id': body.get('entity_id'),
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


@app.route('/api/admin/employees/report', methods=['GET'])
@check_role(['admin', 'manager'])
def employees_lead_report():
    """تقرير شامل: كل موظف وكام ليد أخد + توزيع الحالات + نشاطه."""
    try:
        emps = db.table('employees').select(
            'id, full_name, email, role, total_calls, total_messages, total_deals'
        ).eq('is_active', True).execute().data or []
        from collections import defaultdict
        agg = defaultdict(lambda: defaultdict(int))
        page = 0
        while True:
            rows = db.table('leads').select('assigned_to, status').range(page * 1000, page * 1000 + 999).execute().data or []
            for l in rows:
                aid = l.get('assigned_to')
                if not aid:
                    continue
                agg[aid]['total'] += 1
                agg[aid][l.get('status') or 'new'] += 1
            if len(rows) < 1000:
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
        return success_response({'report': report, 'unassigned': agg.get(None, {}).get('total', 0)})
    except Exception as e:
        return error_response(f'فشل التقرير: {str(e)}', 500)


@app.route('/api/admin/employees/<user_id>/profile', methods=['GET'])
@require_auth
@cached_response(ttl=20)
def admin_employee_profile(user_id):
    """بروفايل تفصيلي لموظف — بيانات أساسية + إحصائيات + شارات + آخر النشاطات."""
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
        with contextlib.suppress(Exception):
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
            pass

        # Recent leads (5 most recently updated)
        recent_leads = []
        try:
            r = db.table('leads').select('id, name, phone, status, updated_at').eq(
                'assigned_to', user_id
            ).order('updated_at', desc=True).limit(5).execute()
            recent_leads = r.data or []
        except Exception:
            pass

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
                pass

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
        with contextlib.suppress(Exception):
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
        with contextlib.suppress(Exception):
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
        with contextlib.suppress(Exception):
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


@app.route('/api/admin/online-users', methods=['GET'])
@require_auth
@cached_response(ttl=10)
def admin_online_users():
    """الموظفين الفاتحين السيستم في آخر 5 دقايق."""
    try:
        cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
        r = db.table('employees').select(
            'id, full_name, email, avatar_color, role, title, level, last_seen_at, is_locked'
        ).gte('last_seen_at', cutoff).order('last_seen_at', desc=True).execute()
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
            'id, email, full_name, role, level, title, total_xp, syb_coins, total_deals, total_leads, status, avatar_color, professional_mode, created_at'
        ).order('created_at', desc=True).execute()
        return success_response({'employees': result.data})
    except Exception:
        result = db.table('employees').select(
            'id, email, full_name, role, level, title, total_xp, syb_coins, total_deals, total_leads, created_at'
        ).order('created_at', desc=True).execute()
        return success_response({'employees': result.data})


@app.route('/api/admin/employees', methods=['POST'])
@check_role(['admin'])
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
    if role not in ('sales_agent', 'manager', 'admin'):
        return error_response('الدور لازم يكون sales_agent أو manager أو admin', 400)

    # ── Seats limit check (Disabled to allow adding more employees) ──
    # with contextlib.suppress(Exception):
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
                pass
            if user_id:
                with contextlib.suppress(Exception):
                    supabase.auth.admin.update_user_by_id(user_id, {'password': password})
            else:
                return error_response('الإيميل مسجّل في نظام الدخول — جرّب إيميل مختلف', 409)
        else:
            return error_response(f'فشل إنشاء حساب الدخول: {ce}', 500)

    # ── 2) حفظ بيانات الموظف (مع fallback لو في عمود ناقص) ──
    full_emp = {
        'id': user_id, 'email': email, 'full_name': full_name, 'role': role,
        'title': title or ('مدير' if role == 'admin' else 'موظف مبيعات'),
        'level': 1, 'total_xp': 0, 'current_xp': 0, 'syb_coins': 0,
        'total_deals': 0, 'total_leads': 0, 'avatar_color': '#00e5ff',
        'stamina': 100, 'max_stamina': 100, 'status': 'working',
    }
    try:
        result = db.table('employees').upsert(full_emp).execute()
    except Exception as ie:
        with contextlib.suppress(Exception):
            app.logger.warning(f'employee upsert full failed: {ie} — retry minimal')
        try:
            result = db.table('employees').upsert({
                'id': user_id, 'email': email, 'full_name': full_name, 'role': role,
            }).execute()
        except Exception as ie2:
            return error_response(f'اتعمل حساب الدخول بس فشل حفظ بيانات الموظف: {ie2}', 500)
    return success_response(result.data[0] if result.data else full_emp, 'تم إنشاء الموظف بنجاح ✅', 201)


@app.route('/api/admin/employees/<user_id>', methods=['PATCH'])
@check_role(['admin'])
@audit_log('employee_update', target_type='employee')
def update_employee(user_id):
    """تعديل بيانات موظف (دور، وضع احترافي، الخ)"""
    try:
        body = request.get_json() or {}
        allowed = ['role', 'professional_mode', 'title', 'full_name', 'team', 'team_id', 'email']
        updates = {k: body[k] for k in allowed if k in body}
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
        return success_response(result.data[0] if result.data else {}, 'تم تعديل الموظف ✅')
    except Exception as e:
        return error_response(f"Employee Update Error: {str(e)}", 500)


@app.route('/api/admin/employees/<user_id>/lock', methods=['POST'])
@check_role(['admin'])
@audit_log('employee_locked', 'employee')
def lock_employee(user_id):
    """قفل الموظف — يمنعه من تسجيل الدخول."""
    try:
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
@check_role(['admin'])
@audit_log('employee_unlocked', 'employee')
def unlock_employee(user_id):
    """فتح القفل — يسمح للموظف بتسجيل الدخول مرة أخرى."""
    try:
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
@check_role(['admin'])
@audit_log('employee_delete', target_type='employee')
def delete_employee(user_id):
    """حذف موظف (auth + employee record)"""
    if user_id == request.user_id:
        return error_response('مش ممكن تحذف نفسك', 400)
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
        ]
        for tbl in emp_id_tables:
            with contextlib.suppress(Exception):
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
            with contextlib.suppress(Exception):
                db.table(tbl).delete().eq(col, user_id).execute()
        # فك ربط الليدز + locks
        with contextlib.suppress(Exception):
            db.table('leads').update({'assigned_to': None}).eq('assigned_to', user_id).execute()
        with contextlib.suppress(Exception):
            db.table('leads').update({'locked_by': None, 'locked_at': None}).eq('locked_by', user_id).execute()
        # listings/transactions agent references (SET NULL)
        for tbl in ['listings', 'transactions', 'owner_contacts', 'viewing_requests', 'change_requests']:
            with contextlib.suppress(Exception):
                db.table(tbl).update({'agent_id': None}).eq('agent_id', user_id).execute()

        db.table('employees').delete().eq('id', user_id).execute()
        with contextlib.suppress(Exception):
            supabase.auth.admin.delete_user(user_id)
        return success_response(None, 'تم حذف الموظف')
    except Exception as e:
        return error_response(f'خطأ في الحذف: {str(e)}', 500)


# ==================== PUSH NOTIFICATIONS ====================

def send_push_to_employee(employee_id: str, title: str, body: str, url: str = '/agent'):
    """ابعت Push Notification لموظف محدد (كل أجهزته)."""
    vapid_private = os.getenv('VAPID_PRIVATE_KEY', '')
    vapid_email = os.getenv('VAPID_EMAIL', 'mailto:admin@al-saeb-crm.online')

    def _send():
        try:
            subs = db.table('push_subscriptions').select('*').eq(
                'employee_id', employee_id).execute()
            for row in (subs.data or []):
                platform = row.get('platform') or 'web'
                if platform in ('android', 'ios'):
                    device_token = row.get('device_token')
                    if device_token:
                        firebase_client.send_fcm_push(
                            device_token=device_token,
                            title=title,
                            body=body,
                            data={'url': url}
                        )
                else:  # web push
                    if not vapid_private:
                        continue
                    sub_info = row.get('subscription')
                    if not sub_info:
                        continue
                    if isinstance(sub_info, str):
                        sub_info = json.loads(sub_info)
                    try:
                        from pywebpush import WebPushException, webpush
                        webpush(
                            subscription_info=sub_info,
                            data=json.dumps({'title': title, 'body': body, 'url': url}),
                            vapid_private_key=vapid_private,
                            vapid_claims={'sub': vapid_email},
                            timeout=10,
                        )
                    except WebPushException:
                        # Subscription expired — clean up
                        with contextlib.suppress(Exception):
                            db.table('push_subscriptions').delete().eq(
                                'id', row['id']).execute()
        except Exception:
            pass
    threading.Thread(target=_send, daemon=True).start()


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

        msgs = db.table('whatsapp_messages').select('*').eq(
            'lead_id', lead_id
        ).order('created_at', desc=True).limit(15).execute()

        hint = ai_client.analyze_lead(lead.data, msgs.data or [])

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
        pass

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

        result = importer.insert_with_client(
            supabase, leads, projects, ad_tags=ad_tags, quiet=True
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
            with contextlib.suppress(Exception):
                rows = db.table('leads').select('phone_clean').in_(
                    'phone_clean', chunk
                ).execute().data or []
                existing.update(r.get('phone_clean') for r in rows if r.get('phone_clean'))

        fresh = [ld for ld in leads if ld['phone_clean'] not in existing]
        already = len(leads) - len(fresh)

        inserted = 0
        if fresh:
            result = importer.insert_with_client(supabase, fresh, set(), quiet=True)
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


@app.route('/api/admin/dashboard/stats', methods=['GET'])
@check_role(['admin', 'manager'])
def admin_stats_advanced():
    """
    Complex Admin Analytics including conversion funnel and performance trends.
    This query is designed to be heavy but highly detailed for a CEO level overview.
    """
    try:
        # 1. Pipeline Overview
        counts = db.rpc('get_pipeline_stats').execute()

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
                cstat = db.table('leads').select('status', count='exact').eq('project_id', c['id']).execute()
                won = db.table('leads').select('id', count='exact').eq('project_id', c['id']).eq('status', 'closed_won').execute()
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

WHATSAPP_APP_SECRET = os.getenv('WHATSAPP_APP_SECRET', '')

def verify_whatsapp_signature(raw_body: bytes, signature_header: str) -> bool:
    """
    تحقق من صحة توقيع Meta على الـ webhook.
    Meta بتبعت X-Hub-Signature-256: sha256=<hex>
    """
    if not WHATSAPP_APP_SECRET or not signature_header:
        return False
    try:
        prefix, hex_sig = signature_header.split('=', 1)
    except ValueError:
        return False
    if prefix != 'sha256':
        return False
    expected = hmac.new(
        WHATSAPP_APP_SECRET.encode('utf-8'),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, hex_sig)


# (audit_log + rate_limit moved up near check_role for import-time availability)


# ==================== LEAD LOCKING ====================

@app.route('/api/leads/<lead_id>/lock', methods=['POST'])
@rate_limit('lead_lock', max_per_min=60)
def lock_lead(lead_id):
    """احجز ليد عشان محدش تاني يفتحه في نفس الوقت."""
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
        is_admin = emp.data and emp.data.get('role') in ('admin', 'manager')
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
            if not (_me.data and _me.data.get('role') in ('admin', 'manager')) and not _partner_can_access_lead(lead_id, request.user_id, owner.data.get('assigned_to')):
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
        with contextlib.suppress(Exception):
            _emp = db.table('employees').select('role').eq(
                'id', request.user_id
            ).single().execute()
            my_role = (_emp.data or {}).get('role')
        q = db.table('lead_notes').update(updates).eq('id', note_id)
        if my_role not in ('admin', 'manager'):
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
        if not (_me.data and _me.data.get('role') in ('admin', 'manager')):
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
    بنعتمد على RLS في Supabase للتحقق من الصلاحية.
    """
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
            q = q.or_(f"name.ilike.%{search}%,slug.ilike.%{search}%")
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
        with contextlib.suppress(Exception):
            db.table('leads').update({'project_id': None}).eq('project_id', project_id).execute()
        with contextlib.suppress(Exception):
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
        with contextlib.suppress(Exception):
            db.table('leads').update({'project_id': None}).in_('project_id', project_ids).execute()
        with contextlib.suppress(Exception):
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


# ==================== COMPETITIONS ====================

@app.route('/api/competitions', methods=['GET'])
@require_auth
def list_competitions():
    """كل المسابقات مع ترتيب المشاركين."""
    try:
        status = request.args.get('status', 'active')
        comps = db.table('competitions').select('*').eq(
            'status', status
        ).order('starts_at', desc=True).execute()
        return success_response({'competitions': comps.data})
    except Exception as e:
        return error_response(f"Competitions Error: {str(e)}", 500)


@app.route('/api/competitions', methods=['POST'])
@check_role(['admin'])
@audit_log('competition_create', target_type='competition')
def create_competition():
    """إنشاء مسابقة جديدة."""
    data = request.json or {}
    required = {'title', 'starts_at', 'ends_at'}
    if not required.issubset(data.keys()):
        return error_response(f'Missing fields: {required - set(data.keys())}')

    try:
        result = db.table('competitions').insert({
            'title':            data['title'],
            'description':      data.get('description'),
            'competition_type': data.get('competition_type', 'team_vs_team'),
            'metric':           data.get('metric', 'total_xp'),
            'starts_at':        data['starts_at'],
            'ends_at':          data['ends_at'],
            'prize_xp':         data.get('prize_xp', 0),
            'prize_coins':      data.get('prize_coins', 0),
        }).execute()
        return success_response(result.data[0], 'Competition created', 201)
    except Exception as e:
        return error_response(f"Create Competition Error: {str(e)}", 500)


@app.route('/api/competitions/<comp_id>/join', methods=['POST'])
@require_auth
def join_competition(comp_id):
    """اشترك في مسابقة كفرد أو كفريق."""
    data = request.json or {}
    team_id = data.get('team_id')

    try:
        exists = db.table('competition_participants').select('id').eq(
            'competition_id', comp_id
        ).or_(
            f'employee_id.eq.{request.user_id}' +
            (f',team_id.eq.{team_id}' if team_id else '')
        ).execute()
        if exists.data:
            return error_response('Already joined', 409)

        result = db.table('competition_participants').insert({
            'competition_id': comp_id,
            'employee_id':    None if team_id else request.user_id,
            'team_id':        team_id,
        }).execute()
        return success_response(result.data[0], 'Joined')
    except Exception as e:
        return error_response(f"Join Error: {str(e)}", 500)


@app.route('/api/competitions/<comp_id>/leaderboard', methods=['GET'])
@require_auth
def competition_leaderboard(comp_id):
    """ترتيب مسابقة — بيحدّث السكور قبل الرد."""
    try:
        db.rpc('refresh_competition_scores', {
            'p_comp_id': comp_id,
        }).execute()

        result = db.table('competition_participants').select(
            '*, employees(full_name, avatar_url, level), teams(name, color)'
        ).eq('competition_id', comp_id).order('rank').execute()

        return success_response({'standings': result.data})
    except Exception as e:
        return error_response(f"Competition Leaderboard Error: {str(e)}", 500)


@app.route('/api/competitions/<comp_id>/finalize', methods=['POST'])
@check_role(['admin'])
@audit_log('competition_finalize', target_type='competition')
def finalize_comp(comp_id):
    """اقفل المسابقة ووزع الجوايز."""
    try:
        result = db.rpc('finalize_competition', {
            'p_comp_id': comp_id,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            # رسالة عربية مفهومة بدل JSON خام
            _ar = {'new': 'جديد', 'contacted': 'اتواصل', 'interested': 'مهتم',
                   'meeting_set': 'ميتنج', 'negotiation': 'تفاوض',
                   'closed_won': 'فاز', 'closed_lost': 'خسارة'}
            if payload.get('error') == 'invalid_transition':
                msg = 'لا يمكن تحويل الحالة من "{}" إلى "{}"'.format(
                    _ar.get(payload.get('from'), payload.get('from')),
                    _ar.get(payload.get('to'), payload.get('to')))
                return error_response(msg, 400)
            return error_response(str(payload.get('error')), 400)
        return success_response(payload, 'Competition finalized')
    except Exception as e:
        return error_response(f"Finalize Error: {str(e)}", 500)


# ==================== ADMIN: QUESTS GENERATION ====================

@app.route('/api/admin/quests/generate-daily', methods=['POST'])
@check_role(['admin'])
@audit_log('quests_generate_daily')
def trigger_daily_quests():
    """شغّل generate_daily_quests يدوياً (أو من cron)."""
    try:
        from datetime import datetime as _dt, timedelta as _td
        _t0 = (_dt.utcnow() - _td(seconds=3)).isoformat()
        result = db.rpc('generate_daily_quests').execute()
        with contextlib.suppress(Exception):
            _nq = db.table('quests').select('employee_id').gte('created_at', _t0).eq('status', 'pending').execute()
            _cnt = {}
            for _r in (_nq.data or []):
                _e = _r.get('employee_id')
                if _e: _cnt[_e] = _cnt.get(_e, 0) + 1
            for _eid, _n in _cnt.items():
                _ttl = f'🎯 عندك {_n} مهمة جديدة اليوم' if _n > 1 else '🎯 عندك مهمة جديدة اليوم'
                with contextlib.suppress(Exception):
                    db.table('activity_feed').insert({'employee_id': _eid, 'event_type': 'quest_assigned', 'title': _ttl, 'message': 'افتح «مهامي» وابدأ', 'icon': '🎯', 'is_public': False, 'metadata': {}}).execute()
                with contextlib.suppress(Exception):
                    send_push_to_employee(_eid, '🎯 مهام جديدة', _ttl)
                with contextlib.suppress(Exception):
                    _tks = db.table('device_tokens').select('token').eq('employee_id', _eid).execute()
                    _tl = [_x['token'] for _x in (_tks.data or [])]
                    if _tl:
                        import fcm
                        fcm.send_fcm(_tl, '🎯 مهام جديدة', _ttl, {'type': 'quest'})
        return success_response({'created': result.data}, 'Daily quests generated')
    except Exception as e:
        return error_response(f"Quest Generation Error: {str(e)}", 500)


@app.route('/api/admin/audit-log', methods=['GET'])
@check_role(['admin'])
def get_audit_log():
    """آخر أكشنز الأدمن (audit trail)."""
    try:
        limit = min(int(request.args.get('limit', 100)), 500)
        action = request.args.get('action')
        query = db.table('admin_audit_log').select(
            '*, admin:employees!admin_audit_log_admin_id_fkey(full_name, email)'
        ).order('created_at', desc=True).limit(limit)
        if action:
            query = query.eq('action', action)
        result = query.execute()
        return success_response({'entries': result.data})
    except Exception as e:
        return error_response(f"Audit Log Error: {str(e)}", 500)


@app.route('/api/leads/<lead_id>/assign', methods=['POST'])
@check_role(['admin'])
@audit_log('lead_reassign', target_type='lead')
def assign_single_lead(lead_id):
    """تعيين ليد لموظف معين (يدوي)."""
    data = request.json or {}
    employee_id = data.get('employee_id')
    if not employee_id:
        return error_response('employee_id required')
    try:
        result = db.rpc('assign_lead_to', {
            'p_lead_id':     lead_id,
            'p_employee_id': employee_id,
            'p_admin_id':    request.user_id,
        }).execute()
        payload = result.data or {}
        if payload.get('error'):
            return error_response(payload, 404)
        # 🔔 رنّ على الموظف الجديد
        with contextlib.suppress(Exception):
            ld = db.table('leads').select('name, phone').eq('id', lead_id).single().execute()
            notify_lead_assigned(employee_id, (ld.data or {}).get('name'),
                                 (ld.data or {}).get('phone'), lead_id)
        return success_response(payload, 'Lead reassigned')
    except Exception as e:
        return error_response(f"Assign Error: {str(e)}", 500)


@app.route('/api/admin/leads/export', methods=['GET'])
@check_role(['admin'])
@audit_log('leads_export', target_type='lead')
def export_leads_csv():
    """تصدير الليدز إلى CSV مع الفلاتر الحالية."""
    try:
        status = request.args.get('status')
        project_id = request.args.get('project_id')
        assigned_to = request.args.get('assigned_to')
        source = request.args.get('source')
        quality = request.args.get('quality')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')

        query = db.table('leads').select(
            'id, name, phone, status, quality, source, contact_count,'
            ' last_contact_at, created_at, assigned_to,'
            ' projects(name)'
        ).eq('is_active', True).limit(10000)
        if status:
            query = query.eq('status', status)
        if project_id:
            query = query.eq('project_id', project_id)
        if assigned_to:
            query = query.eq('assigned_to', assigned_to)
        if source:
            query = query.eq('source', source)
        if quality:
            query = query.eq('quality', quality)
        if date_from:
            query = query.gte('created_at', date_from)
        if date_to:
            query = query.lte('created_at', date_to + 'T23:59:59')

        rows = query.execute().data or []

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            'id', 'name', 'phone', 'status', 'quality',
            'project', 'contact_count', 'last_contact_at',
            'created_at', 'assigned_to',
        ])
        for r in rows:
            writer.writerow([
                r.get('id', ''),
                r.get('name') or '',
                r.get('phone') or '',
                r.get('status') or '',
                r.get('quality') or '',
                (r.get('projects') or {}).get('name', ''),
                r.get('contact_count') or 0,
                r.get('last_contact_at') or '',
                r.get('created_at') or '',
                r.get('assigned_to') or '',
            ])

        csv_data = buf.getvalue()
        buf.close()
        filename = f"leads_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.csv"
        return Response(
            '\ufeff' + csv_data,  # BOM for Excel Arabic support
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'},
        )
    except Exception as e:
        return error_response(f"Export Error: {str(e)}", 500)


@app.route('/api/admin/leaderboard/refresh', methods=['POST'])
@check_role(['admin'])
@audit_log('leaderboard_refresh')
def refresh_leaderboard_period():
    """حدّث الـ leaderboard لفترة معينة (daily/weekly/monthly/all_time)."""
    period = (request.json or {}).get('period', 'weekly')
    if period not in {'daily', 'weekly', 'monthly', 'all_time'}:
        return error_response('Invalid period')
    try:
        result = db.rpc('refresh_leaderboard', {
            'p_period': period,
        }).execute()
        return success_response({
            'period': period,
            'rows':   result.data,
        }, 'Leaderboard refreshed')
    except Exception as e:
        return error_response(f"Leaderboard Refresh Error: {str(e)}", 500)


# ==================== WHATSAPP INBOUND WEBHOOK ====================

def _is_bot_conversation_active(phone: str) -> bool:
    """Check if there's an active bot conversation (not yet handed off) for this phone."""
    try:
        r = db.table('bot_conversations').select('state').eq(
            'whatsapp_number', phone
        ).order('created_at', desc=True).limit(1).execute()
        if not r.data:
            return False
        return (r.data[0].get('state') or '') == 'active'
    except Exception:
        return False


def _auto_create_lead_from_whatsapp(phone_clean: str, msg: dict) -> dict | None:
    """
    إنشاء ليد جديد تلقائي لما رقم مش موجود يبعت رسالة واتساب.
    بيكتشف لو جاي من إعلان (Click-to-WhatsApp) ويربطه بالحملة.
    """
    try:
        referral = msg.get('referral') or {}
        profile_name = msg.get('profile_name') or None

        # تحديد المصدر والحملة
        source = 'whatsapp'
        ad_campaign_id = None
        utm_source = None
        utm_medium = None
        utm_campaign = None
        quality = 'warm'  # جاي من واتساب = مهتم

        # لو جاي من إعلان (Click-to-WhatsApp ad)
        if referral.get('source_type') == 'ad' or referral.get('source_id'):
            source = 'instagram_click_to_whatsapp'
            utm_source = 'instagram'
            utm_medium = 'paid'
            utm_campaign = referral.get('headline') or referral.get('body') or None
            quality = 'hot'  # جاي من إعلان وبادر بالتواصل = ساخن

            # حاول تلاقي الحملة من platform_campaign_id أو من الاسم
            source_id = referral.get('source_id', '')
            if source_id:
                camp = db.table('ad_campaigns').select('id').eq(
                    'platform_campaign_id', source_id
                ).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

            # لو ما لقيناش بالـ ID، جرب بالـ headline
            if not ad_campaign_id and referral.get('headline'):
                camp = db.table('ad_campaigns').select('id').ilike(
                    'name', f"%{referral['headline'][:50]}%"
                ).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

            # لو لسه ما لقيناش، جرب أي حملة Instagram نشطة
            if not ad_campaign_id:
                camp = db.table('ad_campaigns').select('id').eq(
                    'platform', 'instagram'
                ).eq('status', 'active').order('created_at', desc=True).limit(1).execute()
                if camp.data:
                    ad_campaign_id = camp.data[0]['id']

        # إنشاء الليد
        row = {
            'phone': phone_clean,
            'phone_clean': phone_clean,
            'name': profile_name,
            'source': source,
            'status': 'new',
            'quality': quality,
            'ad_campaign_id': ad_campaign_id,
            'utm_source': utm_source,
            'utm_medium': utm_medium,
            'utm_campaign': utm_campaign,
            'imported_from': 'whatsapp_auto',
            'last_contact_at': datetime.utcnow().isoformat(),
            'contact_count': 0,
        }

        result = db.table('leads').insert(row).execute()
        if not result.data:
            return None

        new_lead = result.data[0]

        # تحديث عداد الحملة لو مربوط
        if ad_campaign_id:
            db.table('ad_campaigns').update({
                'webhook_leads_count': db.table('ad_campaigns').select(
                    'webhook_leads_count'
                ).eq('id', ad_campaign_id).single().execute().data.get('webhook_leads_count', 0) + 1,
                'updated_at': datetime.utcnow().isoformat(),
            }).eq('id', ad_campaign_id).execute()

        # التوزيع التلقائي — round-robin على الإيجنت النشطين
        _auto_assign_lead(new_lead['id'])

        # Outbound webhook
        fire_webhooks('lead.created', new_lead)

        return new_lead
    except Exception:
        return None


@app.route('/api/webhooks/whatsapp', methods=['POST'])
def whatsapp_inbound():
    """
    يستقبل الرسايل الجاية من WhatsApp Business API.
    بيربطها بالليد عن طريق phone_clean.
    لو الرقم مش موجود — بينشئ ليد جديد تلقائي.
    لو جاي من إعلان (Click-to-WhatsApp) — بيربطه بالحملة.
    محمي بـ HMAC signature verification (Meta standard).
    """
    # 🔐 تحقق من التوقيع قبل أي حاجة
    if WHATSAPP_APP_SECRET:
        sig = request.headers.get('X-Hub-Signature-256', '')
        if not verify_whatsapp_signature(request.get_data(), sig):
            return error_response('Invalid signature', 401)

    try:
        payload = request.json or {}
        # يدعم صيغة Meta الأصلية (entry[].changes[]) والصيغة المبسطة
        if 'entry' in payload:
            msgs = whatsapp_client.parse_webhook(payload)
        else:
            msgs = [{
                'from':         (payload.get('from') or '').lstrip('+'),
                'text':         payload.get('text'),
                'message_id':   payload.get('message_id'),
                'type':         payload.get('type', 'text'),
                'profile_name': payload.get('profile_name'),
                'referral':     payload.get('referral'),
            }]

        processed = 0
        new_leads = 0
        for m in msgs:
            from_phone = (m.get('from') or '').strip()
            text = m.get('text') or ''
            if not from_phone:
                continue

            is_new = False
            lead = db.table('leads').select(
                'id, assigned_to, contact_count'
            ).eq('phone_clean', from_phone).eq('is_active', True).limit(1).execute()

            # ===== AUTO-CREATE LEAD لو الرقم مش موجود =====
            if not lead.data:
                new_lead = _auto_create_lead_from_whatsapp(from_phone, m)
                if not new_lead:
                    continue
                lead_data = [new_lead]
                new_leads += 1
                is_new = True
            else:
                lead_data = lead.data

            target = lead_data[0]

            db.table('whatsapp_messages').insert({
                'lead_id':       target['id'],
                'employee_id':   target.get('assigned_to'),
                'direction':     'inbound',
                'message_text':  text,
                'message_type':  m.get('type', 'text'),
                'wa_message_id': m.get('message_id'),
                'wa_status':     'received',
            }).execute()

            db.table('leads').update({
                'last_contact_at': datetime.utcnow().isoformat(),
                'contact_count':   (target.get('contact_count') or 0) + 1,
            }).eq('id', target['id']).execute()

            # mark as read in Meta
            whatsapp_client.mark_as_read(m.get('message_id'))

            # 🤖 BOT HANDLING — لو الليد جديد أو مفيش موظف مكلف بيه أو لسه البوت بيتعامل معاه
            try:
                from bot_agents import handle_incoming_message
                bot_active = _is_bot_conversation_active(from_phone)
                if (not target.get('assigned_to')) or is_new or bot_active:
                    bot_media = None
                    if m.get('media_id') and m.get('type') in ('image', 'document', 'audio'):
                        bot_media = {
                            'media_id': m.get('media_id'),
                            'type': m.get('type'),
                            'mime_type': m.get('mime_type'),
                        }
                    bot_result = handle_incoming_message(supabase, from_phone, text, bot_media, m.get('referral'))
                    if bot_result.get('reply'):
                        whatsapp_client.send_text(from_phone, bot_result['reply'])
                    # send brochure/document if the bot requested it
                    out_media = bot_result.get('media')
                    if out_media and out_media.get('url'):
                        whatsapp_client.send_document(
                            from_phone, out_media['url'],
                            out_media.get('filename'), out_media.get('caption'),
                        )
                    # If bot handed off, assign the lead to the chosen human
                    if bot_result.get('handoff_to') and target.get('id'):
                        db.table('leads').update({
                            'assigned_to': bot_result['handoff_to'],
                        }).eq('id', target['id']).execute()
                        target['assigned_to'] = bot_result['handoff_to']
                    # Send notification to the human about the handoff
                    notify = bot_result.get('notify')
                    if notify and notify.get('employee_id'):
                        send_push_to_employee(
                            notify['employee_id'],
                            notify.get('title', 'إشعار جديد'),
                            notify.get('body', ''),
                            f"/agent#lead-{target['id']}" if target.get('id') else '/agent',
                        )
            except Exception as bot_err:
                logger.error('Bot handler error: %s', bot_err, exc_info=True)

            # 🎮 XP للموظف لأن العميل رد عليه
            if target.get('assigned_to'):
                xp_config = XP_CONFIG['whatsapp_received']
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': target['assigned_to'],
                    'p_xp':          xp_config['xp'],
                    'p_coins':       xp_config['coins'],
                    'p_reason':      'العميل رد على رسالة',
                    'p_ref_type':    'action',
                }).execute()
                db.table('actions_log').insert({
                    'employee_id': target['assigned_to'],
                    'lead_id':     target['id'],
                    'action':      'whatsapp_received',
                    'xp_earned':   xp_config['xp'],
                }).execute()
            processed += 1

            # 📱 Push Notification للموظف
            if target.get('assigned_to'):
                send_push_to_employee(
                    target['assigned_to'],
                    f"📩 رسالة من {target.get('name') or from_phone}",
                    text[:100] if text else 'رسالة جديدة',
                    f"/agent#lead-{target['id']}",
                )

            # Outbound webhook event
            fire_webhooks('whatsapp.inbound', {
                'lead_id': target['id'], 'from': from_phone,
                'text': text, 'is_new_lead': is_new,
            })

        return success_response({
            'processed': processed,
            'new_leads_created': new_leads,
        }, 'Webhook handled')
    except Exception as e:
        return error_response(f"Webhook Error: {str(e)}", 500)


# Meta GET verification (initial webhook setup)
@app.route('/api/webhooks/whatsapp', methods=['GET'])
def whatsapp_verify():
    """Meta بيبعت GET request أول مرة للتحقق من الـ webhook."""
    verify_token = os.getenv('WHATSAPP_VERIFY_TOKEN', '') or FB_VERIFY_TOKEN
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    if mode == 'subscribe' and token == verify_token and verify_token:
        return challenge or '', 200
    return 'forbidden', 403


# ==================== BOT FOLLOW-UPS & ANALYTICS ====================

@app.route('/api/bot/followups/run', methods=['POST'])
def bot_run_followups():
    """يشغّل المتابعة التلقائية لمحادثات البوت الساكتة + إعادة تفعيل الـ handoffs المعلّقة.
    محمي بـ CRON_SECRET (header: X-Cron-Secret) عشان يتنده من جدول/كرون.
    """
    secret = os.getenv('CRON_SECRET', '')
    if secret and request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)
    try:
        from bot_agents import reactivate_stale_handoffs, run_followups
        idle = int(request.args.get('idle_hours', 24))
        sent = 0
        for item in run_followups(supabase, idle_hours=idle):
            if item.get('phone') and item.get('message'):
                whatsapp_client.send_text(item['phone'], item['message'])
                sent += 1
        reactivated = 0
        for item in reactivate_stale_handoffs(supabase):
            reactivated += 1
            if item.get('employee_id'):
                send_push_to_employee(
                    item['employee_id'], '⏰ عميل مستني رد',
                    'فيه عميل اتحوّل لك من فترة ومردتش — رجّعناه للبوت مؤقتاً.', '/agent',
                )
        return success_response({'followups_sent': sent, 'reactivated': reactivated})
    except Exception as e:
        return error_response(f'followups error: {str(e)}', 500)


@app.route('/api/bot/analytics', methods=['GET'])
@check_role(['admin'])
def bot_get_analytics():
    """إحصائيات أداء البوت (للأدمن)."""
    try:
        from bot_agents import bot_analytics
        return success_response(bot_analytics(supabase))
    except Exception as e:
        return error_response(f'analytics error: {str(e)}', 500)


@app.route('/api/escalations/run', methods=['POST'])
def escalations_run():
    """يبعت/يفكّر الموظفين بالعملاء المحوّلين (كل 30 دقيقة، ودفعة الصبح بعد الهدوء).
    محمي بـ CRON_SECRET. send عبر الـ QR gateway."""
    secret = os.getenv('CRON_SECRET', '')
    if secret and request.headers.get('X-Cron-Secret', '') != secret:
        return error_response('forbidden', 403)
    try:
        import escalation
        return success_response(escalation.run_escalations(supabase, wa_gateway.send_message))
    except Exception as e:
        return error_response(f'escalations error: {str(e)}', 500)


@app.route('/api/my/handoffs', methods=['GET'])
@require_auth
def my_handoffs():
    """تحويلات/محادثات البوت الخاصة بالموظف الحالي فقط (للأيجنت)."""
    try:
        r = db.table('lead_handoffs').select(
            'id, customer_name, customer_phone, status, summary, recommended_action, created_at'
        ).eq('employee_id', request.user_id).order('created_at', desc=True).limit(100).execute()
        return success_response({'handoffs': r.data or []})
    except Exception:
        return success_response({'handoffs': []})


@app.route('/api/handoffs', methods=['GET'])
@check_role(['admin', 'manager'])
def list_handoffs():
    """سجل تحويل العملاء للموظفين + حالتها (للمدير)."""
    try:
        q = db.table('lead_handoffs').select('*').order('created_at', desc=True).limit(200)
        status = request.args.get('status')
        if status:
            q = q.eq('status', status)
        rows = q.execute()
        return success_response({'handoffs': rows.data or []})
    except Exception:
        return success_response({'handoffs': []})


@app.route('/api/handoffs/stats', methods=['GET'])
@check_role(['admin', 'manager'])
def handoffs_stats():
    """لكل موظف: مين معاه، كام عميل، كام اتصال/رسالة/متابعة (للمدير)."""
    try:
        import escalation
        return success_response({'employees': escalation.employee_stats(supabase)})
    except Exception as e:
        return error_response(f'stats error: {str(e)}', 500)


@app.route('/api/bot/outreach/harvest', methods=['POST'])
@check_role(['admin'])
def bot_outreach_harvest():
    """يحصد كل الأرقام المعروفة ويضمن إنها موجودة كـ leads (للأدمن)."""
    try:
        import outreach
        return success_response(outreach.harvest_numbers(supabase))
    except Exception as e:
        return error_response(f'harvest error: {str(e)}', 500)


@app.route('/api/bot/outreach/run', methods=['POST'])
def bot_outreach_run():
    """يبعت قالب التواصل الجماعي على باتش (resumable). شغّلها يومياً لحد ما تخلّص.
    محمي بـ CRON_SECRET (X-Cron-Secret) أو دور admin.
    Body/Query: template (اسم القالب المعتمد), language (افتراضي ar), daily_cap.
    """
    secret = os.getenv('CRON_SECRET', '')
    if secret and request.headers.get('X-Cron-Secret', '') != secret and not getattr(request, 'user_id', None):
        return error_response('forbidden', 403)
    try:
        import outreach
        body = request.get_json(silent=True) or {}
        template = body.get('template') or request.args.get('template') or os.getenv('OUTREACH_TEMPLATE', '')
        language = body.get('language') or 'ar'
        daily_cap = int(body.get('daily_cap') or request.args.get('daily_cap') or 1000)
        if not template:
            return error_response('template مطلوب — لازم قالب معتمد من Meta', 400)

        def _send(phone, tpl, lang, variables):
            return whatsapp_client.send_template(phone, tpl, lang, variables)

        result = outreach.run_bulk_outreach(supabase, _send, template, language, daily_cap)
        return success_response(result)
    except Exception as e:
        return error_response(f'outreach error: {str(e)}', 500)


# =====================================================================
# PHASE 9 — BUSINESS FEATURES
#   * Password reset + 2FA
#   * Granular permissions
#   * Data retention (archive + GDPR delete)
#   * Stripe billing webhook (scaffold)
# =====================================================================

# ---------- 9.0  permission helpers ----------------------------------

def has_permission(user_id: str, perm_code: str) -> bool:
    """Check role→permission via the role_permissions table."""
    try:
        emp = db.table('employees').select('role').eq('id', user_id).single().execute()
        role = (emp.data or {}).get('role')
        if not role:
            return False
        row = db.rpc('has_permission', {'p_role': role, 'p_permission': perm_code}).execute()
        return bool(row.data)
    except Exception:
        return False


def require_permission(perm_code):
    """Decorator: 403 unless the caller's role holds the named permission."""
    def decorator(f):
        @wraps(f)
        @require_auth
        def wrapped(*args, **kwargs):
            if not has_permission(request.user_id, perm_code):
                return error_response(f'Missing permission: {perm_code}', 403)
            return f(*args, **kwargs)
        return wrapped
    return decorator


@app.route('/api/me/permissions', methods=['GET'])
@require_auth
def my_permissions():
    try:
        emp = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        role = (emp.data or {}).get('role', 'agent')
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
        pass  # swallow — do not leak whether the email exists
    return success_response({'sent': True}, 'If that email exists, a reset link was sent')


@app.route('/api/auth/password/update', methods=['POST'])
@require_auth
def password_update():
    data = request.json or {}
    new_password = data.get('new_password') or ''
    if len(new_password) < 8:
        return error_response('password must be at least 8 characters', 400)
    try:
        supabase.auth.update_user({'password': new_password})
        return success_response({'updated': True})
    except Exception as e:
        return error_response(str(e), 400)


# ---------- 9.2  MFA / 2FA ------------------------------------------

def _log_mfa(event, factor_type=None):
    with contextlib.suppress(Exception):
        db.table('mfa_audit').insert({
            'user_id': request.user_id,
            'event': event,
            'factor_type': factor_type,
            'ip': request.remote_addr,
            'user_agent': request.headers.get('User-Agent', '')[:255],
        }).execute()


@app.route('/api/auth/mfa/enroll', methods=['POST'])
@require_auth
def mfa_enroll():
    """Returns TOTP secret + QR code URL. Caller then verifies with /mfa/verify."""
    try:
        body = request.json or {}
        friendly = body.get('friendly_name', 'AlSaeb CRM')
        resp = supabase.auth.mfa.enroll({'factor_type': 'totp', 'friendly_name': friendly})
        _log_mfa('enroll', 'totp')
        # resp.data: { id, type, totp: { qr_code, secret, uri } }
        return success_response(getattr(resp, 'data', resp))
    except Exception as e:
        return error_response(f'MFA enroll failed: {e}', 400)


@app.route('/api/auth/mfa/challenge', methods=['POST'])
@require_auth
def mfa_challenge():
    body = request.json or {}
    factor_id = body.get('factor_id')
    if not factor_id:
        return error_response('factor_id required', 400)
    try:
        resp = supabase.auth.mfa.challenge({'factor_id': factor_id})
        return success_response(getattr(resp, 'data', resp))
    except Exception as e:
        _log_mfa('challenge_failed', 'totp')
        return error_response(str(e), 400)


@app.route('/api/auth/mfa/verify', methods=['POST'])
@require_auth
def mfa_verify():
    body = request.json or {}
    factor_id    = body.get('factor_id')
    challenge_id = body.get('challenge_id')
    code         = body.get('code')
    if not all([factor_id, challenge_id, code]):
        return error_response('factor_id, challenge_id, code all required', 400)
    try:
        resp = supabase.auth.mfa.verify({
            'factor_id': factor_id, 'challenge_id': challenge_id, 'code': code,
        })
        _log_mfa('verify', 'totp')
        return success_response(getattr(resp, 'data', resp))
    except Exception as e:
        _log_mfa('challenge_failed', 'totp')
        return error_response(str(e), 400)


@app.route('/api/auth/mfa/unenroll', methods=['POST'])
@require_auth
def mfa_unenroll():
    body = request.json or {}
    factor_id = body.get('factor_id')
    if not factor_id:
        return error_response('factor_id required', 400)
    try:
        supabase.auth.mfa.unenroll({'factor_id': factor_id})
        _log_mfa('unenroll', 'totp')
        return success_response({'unenrolled': True})
    except Exception as e:
        return error_response(str(e), 400)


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
@require_permission('gdpr.delete')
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
    """Stripe's t=...,v1=... HMAC-SHA256 scheme. Skips if no secret configured."""
    secret = os.getenv('STRIPE_WEBHOOK_SECRET', '')
    if not secret:
        return True  # dev mode: accept unsigned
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
            q = q.or_(f"title.ilike.%{search}%,location.ilike.%{search}%,building_name.ilike.%{search}%,reference_number.ilike.%{search}%")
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
                                pass

                    images = item.get('image')
                    if images:
                        if isinstance(images, list):
                            scraped['images'] = [img.get('contentUrl') if isinstance(img, dict) else img for img in images if img]
                        elif isinstance(images, dict):
                            scraped['images'] = [images.get('contentUrl') or images.get('url')]
                        elif isinstance(images, str):
                            scraped['images'] = [images]
        except Exception:
            pass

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
def import_listing_from_url():
    """Import property listing from a public URL."""
    try:
        body = request.get_json()
        if not body or not body.get('url'):
            return error_response('الرابط مطلوب للبدء بالاستيراد')

        url = body['url'].strip()
        scraped = scrape_listing_from_url(url)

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

    def cdata(text):
        if not text:
            return ""
        clean_text = str(text).replace("<![CDATA[", "").replace("]]>", "")
        return f"<![CDATA[{clean_text}]]>"

    for lst in listings:
        ref_num = lst.get('reference_number') or f"ALS-{lst.get('id')[:8].upper()}"
        xml_str += '  <property>\n'
        xml_str += f'    <reference_number>{ref_num}</reference_number>\n'
        xml_str += f'    <permit_number>{lst.get("permit_number") or ""}</permit_number>\n'
        xml_str += f'    <offering_type>{get_offering_type(lst.get("listing_type"), lst.get("property_type"))}</offering_type>\n'
        xml_str += f'    <property_type>{get_pf_property_type(lst.get("property_type"))}</property_type>\n'
        xml_str += f'    <title>{cdata(lst.get("title"))}</title>\n'
        xml_str += f'    <description>{cdata(lst.get("description"))}</description>\n'
        xml_str += f'    <price>{lst.get("price") or ""}</price>\n'
        xml_str += f'    <currency>{lst.get("currency") or "AED"}</currency>\n'
        xml_str += f'    <size>{lst.get("area_sqft") or ""}</size>\n'
        xml_str += f'    <bedroom>{lst.get("bedrooms") or "0"}</bedroom>\n'
        xml_str += f'    <bathroom>{lst.get("bathrooms") or "0"}</bathroom>\n'

        city = lst.get('city') or 'Dubai'
        district = lst.get('district') or lst.get('location') or 'Dubai'
        xml_str += f'    <city>{cdata(city)}</city>\n'
        xml_str += f'    <community>{cdata(district)}</community>\n'
        if lst.get('building_name'):
            xml_str += f'    <property_name>{cdata(lst.get("building_name"))}</property_name>\n'

        if lst.get('lat') is not None and lst.get('lng') is not None:
            xml_str += f'    <latitude>{lst.get("lat")}</latitude>\n'
            xml_str += f'    <longitude>{lst.get("lng")}</longitude>\n'

        furn_val = str(lst.get('furnished')).lower()
        furn_code = "0"
        if 'unfurnished' in furn_val:
            furn_code = "0"
        elif 'partly' in furn_val:
            furn_code = "2"
        elif 'furnished' in furn_val:
            furn_code = "1"
        xml_str += f'    <furnished>{furn_code}</furnished>\n'

        xml_str += f'    <parking>{lst.get("parking_spots") or "0"}</parking>\n'

        agent = lst.get('agents') or {}
        agent_name = agent.get('full_name') or 'Al Saeb Real Estate'
        agent_email = agent.get('email') or 'info@al-saeb.ae'
        agent_phone = agent.get('phone') or '+97140000000'
        xml_str += '    <agent>\n'
        xml_str += f'      <name>{cdata(agent_name)}</name>\n'
        xml_str += f'      <email>{agent_email}</email>\n'
        xml_str += f'      <phone>{agent_phone}</phone>\n'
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


@app.route('/api/feeds/propertyfinder', methods=['GET'])
def feed_propertyfinder():
    """Property Finder XML Feed."""
    try:
        data = db.table('listings')\
            .select('*, agents:employees!listings_agent_id_fkey(full_name, email)')\
            .eq('status', 'available')\
            .execute()

        listings = data.data or []
        xml_content = generate_pf_xml(listings)

        return Response(xml_content, mimetype='application/xml')
    except Exception as e:
        return Response(f"<error>{str(e)}</error>", status=500, mimetype='application/xml')


@app.route('/api/feeds/bayut', methods=['GET'])
def feed_bayut():
    """Bayut XML Feed."""
    try:
        data = db.table('listings')\
            .select('*, agents:employees!listings_agent_id_fkey(full_name, email)')\
            .eq('status', 'available')\
            .execute()

        listings = data.data or []
        xml_content = generate_pf_xml(listings)

        return Response(xml_content, mimetype='application/xml')
    except Exception as e:
        return Response(f"<error>{str(e)}</error>", status=500, mimetype='application/xml')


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


# ==================== EXPENSES & ACCOUNTING (hussein only) ====================
ACCOUNTING_EMAIL = 'hussein@al-saeb-crm.online'


def _is_accountant():
    """المحاسب المخصّص أو أي أدمن — ليهم صلاحية الكتابة في المصروفات والحسابات."""
    try:
        _e = db.table('employees').select('email, role').eq('id', request.user_id).single().execute()
        d = _e.data or {}
        return ((d.get('email') or '').lower() == ACCOUNTING_EMAIL) or (d.get('role') == 'admin')
    except Exception:
        return False


def _can_view_accounts():
    """قراءة لوحة الحسابات — أدمن أو مدير أو المحاسب."""
    try:
        _e = db.table('employees').select('email, role').eq('id', request.user_id).single().execute()
        d = _e.data or {}
        return (d.get('role') in ('admin', 'manager')) or ((d.get('email') or '').lower() == ACCOUNTING_EMAIL)
    except Exception:
        return False


@app.route('/api/expenses', methods=['GET'])
@require_auth
def get_expenses():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        month = request.args.get('month')
        status = request.args.get('status')
        category = request.args.get('category')
        q = db.table('expenses').select(
            '*, creators:employees!expenses_created_by_fkey(full_name)'
        ).order('expense_date', desc=True).limit(1000)
        if month and len(month) == 7:
            y, m = int(month[:4]), int(month[5:7])
            nm = f'{y + 1}-01-01' if m == 12 else f'{y}-{m + 1:02d}-01'
            q = q.gte('expense_date', month + '-01').lt('expense_date', nm)
        if status:
            q = q.eq('status', status)
        if category:
            q = q.eq('category', category)
        try:
            rows = q.execute().data or []
        except Exception:
            # fallback لو join الأسماء مش متاح
            rows = db.table('expenses').select('*').order('expense_date', desc=True).limit(1000).execute().data or []
        total = paid = pending = 0.0
        by_cat = {}
        for r in rows:
            a = float(r.get('amount') or 0); st = r.get('status') or 'paid'
            if st == 'cancelled':
                continue
            total += a
            if st == 'pending':
                pending += a
            else:
                paid += a
            c = r.get('category') or 'other'
            by_cat[c] = by_cat.get(c, 0) + a
        return success_response({'expenses': rows, 'total': total, 'paid': paid,
                                 'pending': pending, 'count': len(rows), 'by_category': by_cat})
    except Exception:
        return success_response({'expenses': [], 'total': 0, 'paid': 0, 'pending': 0, 'count': 0, 'by_category': {}})


@app.route('/api/expenses', methods=['POST'])
@require_auth
def create_expense():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        if body.get('amount') is None:
            return error_response('المبلغ مطلوب', 400)
        row = {
            'label': body.get('label'),
            'category': body.get('category', 'other'),
            'amount': body.get('amount'),
            'currency': body.get('currency', 'AED'),
            'expense_date': body.get('expense_date'),
            'payment_method': body.get('payment_method'),
            'status': body.get('status', 'paid'),
            'note': body.get('note'),
            'created_by': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('expenses').insert(row).execute()
        return success_response({'expense': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/expenses/<eid>', methods=['PATCH'])
@require_auth
def update_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'expense_date', 'payment_method', 'status', 'note']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('expenses').update(updates).eq('id', eid).execute()
        return success_response({'expense': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/expenses/<eid>', methods=['DELETE'])
@require_auth
def delete_expense(eid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        db.table('expenses').delete().eq('id', eid).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/accounting/summary', methods=['GET'])
@require_auth
def accounting_summary():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        _tx = db.table('transactions').select('commission_amount, status, created_at').execute()
        rev_m = defaultdict(float); revenue = 0.0
        for t in (_tx.data or []):
            if t.get('status') in ('approved', 'completed'):
                c = float(t.get('commission_amount') or 0); revenue += c
                if t.get('created_at'):
                    rev_m[t['created_at'][:7]] += c
        _ex = db.table('expenses').select('amount, expense_date').execute()
        exp_m = defaultdict(float); expenses_total = 0.0
        for e in (_ex.data or []):
            a = float(e.get('amount') or 0); expenses_total += a
            if e.get('expense_date'):
                exp_m[str(e['expense_date'])[:7]] += a
        months = sorted(set(list(rev_m.keys()) + list(exp_m.keys())))[-6:]
        monthly = [{'month': mm, 'revenue': rev_m.get(mm, 0), 'expenses': exp_m.get(mm, 0)} for mm in months]
        return success_response({'revenue': revenue, 'expenses': expenses_total, 'net': revenue - expenses_total, 'monthly': monthly})
    except Exception:
        return success_response({'revenue': 0, 'expenses': 0, 'net': 0, 'monthly': []})


# ==================== REVENUES (دفتر الإيرادات) ====================
@app.route('/api/revenues', methods=['GET'])
@require_auth
def get_revenues():
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        month = request.args.get('month')
        status = request.args.get('status')
        category = request.args.get('category')
        q = db.table('revenues').select(
            '*, creators:employees!revenues_created_by_fkey(full_name)'
        ).order('entry_date', desc=True).limit(1000)
        if month and len(month) == 7:
            y, m = int(month[:4]), int(month[5:7])
            nm = f'{y + 1}-01-01' if m == 12 else f'{y}-{m + 1:02d}-01'
            q = q.gte('entry_date', month + '-01').lt('entry_date', nm)
        if status:
            q = q.eq('status', status)
        if category:
            q = q.eq('category', category)
        try:
            rows = q.execute().data or []
        except Exception:
            rows = db.table('revenues').select('*').order('entry_date', desc=True).limit(1000).execute().data or []
        total = paid = pending = 0.0
        by_cat = {}
        for r in rows:
            a = float(r.get('amount') or 0); st = r.get('status') or 'paid'
            if st == 'cancelled':
                continue
            total += a
            if st == 'pending':
                pending += a
            else:
                paid += a
            c = r.get('category') or 'other'
            by_cat[c] = by_cat.get(c, 0) + a
        return success_response({'revenues': rows, 'total': total, 'paid': paid,
                                 'pending': pending, 'count': len(rows), 'by_category': by_cat})
    except Exception:
        return success_response({'revenues': [], 'total': 0, 'paid': 0, 'pending': 0, 'count': 0, 'by_category': {}})


@app.route('/api/revenues', methods=['POST'])
@require_auth
def create_revenue():
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        if body.get('amount') is None:
            return error_response('المبلغ مطلوب', 400)
        row = {
            'label': body.get('label'),
            'category': body.get('category', 'other'),
            'amount': body.get('amount'),
            'currency': body.get('currency', 'AED'),
            'entry_date': body.get('entry_date'),
            'payment_method': body.get('payment_method'),
            'status': body.get('status', 'paid'),
            'note': body.get('note'),
            'lead_id': body.get('lead_id'),
            'transaction_id': body.get('transaction_id'),
            'created_by': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('revenues').insert(row).execute()
        return success_response({'revenue': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/revenues/<rid>', methods=['PATCH'])
@require_auth
def update_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        body = request.get_json() or {}
        allowed = ['label', 'category', 'amount', 'currency', 'entry_date', 'payment_method', 'status', 'note']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('revenues').update(updates).eq('id', rid).execute()
        return success_response({'revenue': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/revenues/<rid>', methods=['DELETE'])
@require_auth
def delete_revenue(rid):
    if not _is_accountant():
        return error_response('غير مصرّح', 403)
    try:
        db.table('revenues').delete().eq('id', rid).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/accounts/ledger-overview', methods=['GET'])
@require_auth
def accounts_ledger_overview():
    """نظرة عامة على دفتري الإيرادات والمصروفات: KPIs + تغيّر شهري + دونات + خط + حسب البند."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        rev = db.table('revenues').select('amount, status, category, label, entry_date').limit(5000).execute().data or []
        exp = db.table('expenses').select('amount, status, category, label, expense_date').limit(5000).execute().data or []

        def agg(rows, date_key):
            total = paid = pending = 0.0
            by_cat = defaultdict(float); by_month = defaultdict(float); by_label = defaultdict(float)
            for r in rows:
                st = r.get('status') or 'paid'
                if st == 'cancelled':
                    continue
                a = float(r.get('amount') or 0); total += a
                if st == 'pending':
                    pending += a
                else:
                    paid += a
                by_cat[r.get('category') or 'other'] += a
                mo = str(r.get(date_key) or '')[:7]
                if mo:
                    by_month[mo] += a
                by_label[r.get('label') or (r.get('category') or 'other')] += a
            return {'total': round(total, 2), 'paid': round(paid, 2), 'pending': round(pending, 2),
                    'by_category': {k: round(v, 2) for k, v in by_cat.items()},
                    'by_month': by_month,
                    'by_label': sorted([{'label': k, 'amount': round(v, 2)} for k, v in by_label.items()],
                                       key=lambda x: x['amount'], reverse=True)[:8]}

        R = agg(rev, 'entry_date'); E = agg(exp, 'expense_date')
        months = sorted(set(list(R['by_month']) + list(E['by_month'])))[-7:]
        monthly = [{'month': m, 'revenue': round(R['by_month'].get(m, 0), 2),
                    'expenses': round(E['by_month'].get(m, 0), 2)} for m in months]

        # تغيّر شهري (آخر شهرين فيهم بيانات)
        def mom(series):
            ms = sorted(series.keys())
            if len(ms) < 2:
                return None
            cur, prev = series[ms[-1]], series[ms[-2]]
            return round((cur - prev) / prev * 100, 1) if prev else None

        net = round(R['total'] - E['total'], 2)
        return success_response({
            'kpis': {
                'revenue_total': R['total'], 'revenue_pending': R['pending'], 'revenue_paid': R['paid'],
                'expense_total': E['total'], 'expense_pending': E['pending'], 'expense_paid': E['paid'],
                'net_profit': net,
                'pending_total': round(R['pending'] + E['pending'], 2),
                'revenue_mom': mom(R['by_month']), 'expense_mom': mom(E['by_month']),
            },
            'monthly': monthly,
            'revenue_by_category': R['by_category'],
            'expense_by_category': E['by_category'],
            'revenue_by_label': R['by_label'],
            'expense_by_label': E['by_label'],
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/ai/status', methods=['GET'])
@check_role(['admin'])
def ai_status():
    """تشخيص الذكاء الاصطناعي: هل فيه مفتاح؟ وهل الاستدعاء بيرجّع رد فعلاً؟"""
    try:
        info = ai_client.ai_provider_info()
        out = {**info, 'live_test': None, 'error': None}
        if info.get('configured') and request.args.get('test') == '1':
            try:
                r = ai_client.generate_text(
                    'رد بكلمة واحدة فقط: تمام', max_tokens=20)
                out['live_test'] = (r or '')[:120] or '(رد فاضي)'
                out['working'] = bool(r)
            except Exception as e:
                out['error'] = str(e)[:200]
                out['working'] = False
        else:
            out['working'] = None
        return success_response(out)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== LEAD POOL — أرشيف الليدز المشترك ====================

@app.route('/api/lead-pool', methods=['GET'])
@require_auth
def lead_pool_list():
    """الليدز المتاحة للجميع (غير مخصّصة لأي موظف). كل الموظفين يشوفوها."""
    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(int(request.args.get('per_page', 50)), 200)
        search = (request.args.get('search') or '').strip()

        start = (page - 1) * per_page

        def _build(cols):
            q = db.table('leads').select(cols, count='exact').is_(
                'assigned_to', 'null').eq('is_active', True)
            if search:
                q = q.or_(f'name.ilike.%{search}%,phone.ilike.%{search}%,email.ilike.%{search}%')
            for arg in ('status', 'source', 'quality'):
                if request.args.get(arg):
                    q = q.eq(arg, request.args[arg])
            return q.order('created_at', desc=True).range(start, start + per_page - 1)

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
            'page': page, 'per_page': per_page,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/lead-pool/claim', methods=['POST'])
@require_auth
@audit_log('claim_leads_from_pool', 'lead')
def lead_pool_claim():
    """الموظف يأخذ ليدز من الأرشيف — تخصيص ذرّي يمنع إن اتنين ياخدوا نفس الليد."""
    try:
        body = request.get_json() or {}
        ids = body.get('lead_ids') or []
        if not ids:
            return error_response('اختر ليد واحد على الأقل', 400)
        if len(ids) > 100:
            return error_response('أقصى عدد 100 ليد في المرة الواحدة', 400)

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
            with contextlib.suppress(Exception):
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
        if role not in ('admin', 'manager'):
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
    is_owner = (subject_type == 'employee' and str(subject_id) == str(request.user_id))
    if is_owner:
        return True, True, False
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
        with contextlib.suppress(Exception):
            docs = db.table('documents').select(
                'id, title, file_url, file_name, mime_type, file_size, category, uploaded_at'
            ).eq('entity_type', subject_type).eq('entity_id', subject_id).is_(
                'deleted_at', 'null').order('uploaded_at', desc=True).execute().data or []

        return success_response({'record': rec, 'documents': docs,
                                 'is_admin': see_sensitive, 'can_edit': can_edit})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/personal-records/<subject_type>/<subject_id>', methods=['PUT'])
@check_role(['admin'])
@audit_log('personal_record_update', 'user')
def upsert_personal_record(subject_type, subject_id):
    """إنشاء/تحديث الملف الشخصي — الأدمن فقط."""
    if subject_type not in ('employee', 'lead'):
        return error_response('نوع غير صحيح', 400)
    try:
        body = request.get_json() or {}
        col = 'employee_id' if subject_type == 'employee' else 'lead_id'
        updates = {}
        for k, v in body.items():
            if k in _PR_FIELDS:
                updates[k] = (v if v not in ('', None) else None)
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


@app.route('/api/personal-records/expiring', methods=['GET'])
@check_role(['admin'])
def expiring_documents():
    """المستندات اللي هتنتهي خلال X يوم (افتراضي 30) — أو منتهية بالفعل."""
    try:
        from datetime import date
        days = int(request.args.get('days', 30))
        today = date.today()
        limit_date = (today + timedelta(days=days)).isoformat()
        rows = db.table('personal_records').select(
            '*, employees(full_name), leads(name)').limit(2000).execute().data or []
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
                if ds <= limit_date:
                    left = (date.fromisoformat(ds) - today).days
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


# ==================== SALES OFFERS (عروض العقارات) ====================

def _notify_employee(employee_id, title, message='', icon='🔔', metadata=None):
    """إشعار عام للموظف: صف في activity_feed + Web Push."""
    if not employee_id:
        return
    with contextlib.suppress(Exception):
        db.table('activity_feed').insert({
            'employee_id': employee_id,
            'event_type': 'offer',
            'title': title,
            'message': message or '',
            'icon': icon,
            'is_public': False,
            'metadata': metadata or {},
        }).execute()
    with contextlib.suppress(Exception):
        send_push_to_employee(employee_id, title, message or '')


def _company_info():
    """بيانات الشركة اللي بتظهر في العروض — من .env مع قيم افتراضية."""
    return {
        'name': os.getenv('COMPANY_NAME', 'AL SAEB Real Estate'),
        'phone': os.getenv('COMPANY_PHONE', ''),
        'email': os.getenv('COMPANY_EMAIL', ''),
        'address': os.getenv('COMPANY_ADDRESS', ''),
        'website': os.getenv('COMPANY_WEBSITE', ''),
        'license': os.getenv('COMPANY_LICENSE', ''),
    }


def _offer_public_url(token):
    base = os.getenv('PUBLIC_BASE_URL', '').rstrip('/') or request.host_url.rstrip('/')
    return f'{base}/offer/{token}'


def _listing_snapshot(row):
    """لقطة مختصرة من العقار عشان العرض ما يتأثرش لو العقار اتعدّل بعدين."""
    keys = ('id', 'title', 'description', 'property_type', 'listing_type', 'price', 'currency',
            'area_sqft', 'bedrooms', 'bathrooms', 'location', 'city', 'district', 'building_name',
            'images', 'features', 'permit_number', 'reference_number', 'floor_number',
            'parking_spots', 'furnished', 'view_type', 'lat', 'lng')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


def _offplan_snapshot(row):
    keys = ('id', 'name', 'developer', 'location', 'city', 'handover_date', 'price_from',
            'price_to', 'description', 'images', 'brochure_url', 'payment_plan', 'amenities')
    return {k: row.get(k) for k in keys if row.get(k) is not None}


@app.route('/api/offers', methods=['GET'])
@require_auth
def list_offers():
    """عروضي (أو كل العروض للأدمن/المدير)."""
    try:
        role = (db.table('employees').select('role').eq(
            'id', request.user_id).single().execute().data or {}).get('role')
        q = db.table('offers').select(
            '*, leads(name, phone), agents:employees!offers_agent_id_fkey(full_name)'
        ).order('created_at', desc=True).limit(300)
        if role not in ('admin', 'manager'):
            q = q.eq('agent_id', request.user_id)
        if request.args.get('status'):
            q = q.eq('status', request.args['status'])
        if request.args.get('lead_id'):
            q = q.eq('lead_id', request.args['lead_id'])
        rows = q.execute().data or []
        stats = {}
        if rows:
            with contextlib.suppress(Exception):
                for it in (db.table('offer_items').select(
                        'offer_id, client_response, snapshot').in_(
                        'offer_id', [r['id'] for r in rows]).execute().data or []):
                    s = stats.setdefault(it['offer_id'],
                                         {'total': 0, 'interested': 0, 'rejected': 0, 'titles': []})
                    s['total'] += 1
                    if it.get('client_response') == 'interested':
                        s['interested'] += 1
                        snap = it.get('snapshot') or {}
                        s['titles'].append(snap.get('title') or snap.get('name') or 'عقار')
                    elif it.get('client_response') == 'rejected':
                        s['rejected'] += 1
        for r in rows:
            s = stats.get(r['id'], {'total': 0, 'interested': 0, 'rejected': 0, 'titles': []})
            r['public_url'] = _offer_public_url(r['token'])
            r['items_count'] = s['total']
            r['interested_count'] = s['interested']
            r['rejected_count'] = s['rejected']
            r['interested_titles'] = s['titles'][:4]
        return success_response({'offers': rows})
    except Exception:
        return success_response({'offers': []})


@app.route('/api/offers', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('create_offer', 'offer')
def create_offer():
    """إنشاء عرض عقاري لمجموعة عقارات."""
    try:
        body = request.get_json() or {}
        listing_ids = body.get('listing_ids') or []
        offplan_ids = body.get('offplan_ids') or []
        if not listing_ids and not offplan_ids:
            return error_response('اختر عقار واحد على الأقل', 400)

        client_name = body.get('client_name')
        client_phone = body.get('client_phone')
        client_email = body.get('client_email')
        lead_id = body.get('lead_id')
        if lead_id and not (client_name and client_phone):
            with contextlib.suppress(Exception):
                ld = db.table('leads').select('name, phone, email').eq(
                    'id', lead_id).single().execute().data or {}
                client_name = client_name or ld.get('name')
                client_phone = client_phone or ld.get('phone')
                client_email = client_email or ld.get('email')

        token = secrets.token_urlsafe(12)
        row = {
            'token': token,
            'title': body.get('title') or 'عرض عقاري',
            'lead_id': lead_id,
            'agent_id': request.user_id,
            'client_name': client_name,
            'client_phone': client_phone,
            'client_email': client_email,
            'note': body.get('note'),
            'discount_pct': body.get('discount_pct') or 0,
            'discount_note': body.get('discount_note'),
            'payment_plan': body.get('payment_plan') or [],
            'valid_until': body.get('valid_until'),
            'status': 'draft',
        }
        row = {k: v for k, v in row.items() if v is not None}
        offer = (db.table('offers').insert(row).execute().data or [{}])[0]
        oid = offer.get('id')

        items = []
        order = 0
        if listing_ids:
            rows = db.table('listings').select('*').in_('id', listing_ids).execute().data or []
            by_id = {r['id']: r for r in rows}
            for lid in listing_ids:
                r = by_id.get(lid)
                if not r:
                    continue
                items.append({'offer_id': oid, 'listing_id': lid,
                              'snapshot': _listing_snapshot(r), 'sort_order': order})
                order += 1
        if offplan_ids:
            rows = db.table('offplan_projects').select('*').in_('id', offplan_ids).execute().data or []
            by_id = {r['id']: r for r in rows}
            for pid in offplan_ids:
                r = by_id.get(pid)
                if not r:
                    continue
                items.append({'offer_id': oid, 'offplan_id': pid,
                              'snapshot': _offplan_snapshot(r), 'sort_order': order})
                order += 1
        if items:
            db.table('offer_items').insert(items).execute()

        offer['public_url'] = _offer_public_url(token)
        return success_response({'offer': offer}, 'تم إنشاء العرض', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/offers/<offer_id>', methods=['GET'])
@require_auth
def get_offer(offer_id):
    try:
        o = db.table('offers').select(
            '*, leads(name, phone), agents:employees!offers_agent_id_fkey(full_name, email)'
        ).eq('id', offer_id).single().execute().data or {}
        o['items'] = db.table('offer_items').select('*').eq(
            'offer_id', offer_id).order('sort_order').execute().data or []
        o['public_url'] = _offer_public_url(o.get('token', ''))
        return success_response({'offer': o})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@app.route('/api/offers/<offer_id>', methods=['DELETE'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('delete_offer', 'offer')
def delete_offer(offer_id):
    try:
        db.table('offers').delete().eq('id', offer_id).execute()
        return success_response({}, 'تم حذف العرض')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/offers/<offer_id>/send', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('send_offer', 'offer')
def send_offer(offer_id):
    """إرسال العرض للعميل — واتساب و/أو إيميل. الرد بيرجّع اللينك للنسخ."""
    try:
        body = request.get_json() or {}
        channels = body.get('channels') or ['link']
        o = db.table('offers').select('*').eq('id', offer_id).single().execute().data or {}
        if not o:
            return error_response('العرض غير موجود', 404)
        url = _offer_public_url(o['token'])
        title = o.get('title') or 'عرض عقاري'
        name = o.get('client_name') or ''
        msg = f"مرحباً {name}\n\n{title}\n\nتقدر تشوف العرض من هنا:\n{url}"
        if o.get('valid_until'):
            msg += f"\n\n⏳ العرض ساري حتى {o['valid_until']}"

        sent = []
        if 'whatsapp' in channels and o.get('client_phone'):
            phone = re.sub(r'\D', '', o['client_phone'])
            ok = False
            with contextlib.suppress(Exception):
                acc = db.table('wa_accounts').select('id').eq(
                    'status', 'connected').limit(1).execute().data
                if acc:
                    wa_gateway.send_message(acc[0]['id'], phone, msg)
                    ok = True
            if not ok:
                with contextlib.suppress(Exception):
                    r = whatsapp_client.send_text(phone, msg)
                    ok = bool(r and r.get('ok'))
            if ok:
                sent.append('whatsapp')

        if 'email' in channels and o.get('client_email'):
            html = (f"<div dir='rtl' style='font-family:Tahoma,Arial'>"
                    f"<p>مرحباً {name}</p><p>{title}</p>"
                    f"<p><a href='{url}' style='background:#2563EB;color:#fff;padding:10px 18px;"
                    f"border-radius:8px;text-decoration:none'>اعرض العقارات</a></p>"
                    f"<p style='color:#666;font-size:12px'>{url}</p></div>")
            send_email(o['client_email'], title, html)
            sent.append('email')

        db.table('offers').update({
            'status': 'sent',
            'sent_at': datetime.utcnow().isoformat(),
            'sent_via': ','.join(sent) if sent else 'link',
            'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', offer_id).execute()

        return success_response({'sent': sent, 'public_url': url}, 'تم إرسال العرض')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ── العام: صفحة العرض + بياناتها + رد العميل (بدون تسجيل دخول) ──
@app.route('/offer/<token>')
def public_offer_page(token):
    return render_template('offer.html', token=token)


@app.route('/api/public/offer/<token>', methods=['GET'])
def public_offer_data(token):
    """بيانات العرض للعميل — بدون توثيق، بالتوكن السري فقط."""
    try:
        from datetime import date
        o = db.table('offers').select('*').eq('token', token).single().execute().data
        if not o:
            return error_response('العرض غير موجود', 404)

        expired = bool(o.get('valid_until')) and str(o['valid_until']) < date.today().isoformat()
        items = db.table('offer_items').select('*').eq(
            'offer_id', o['id']).order('sort_order').execute().data or []

        agent = {}
        if o.get('agent_id'):
            try:
                agent = db.table('employees').select(
                    'full_name, phone, whatsapp, email, work_email, job_title, brn_number, avatar_url'
                ).eq('id', o['agent_id']).single().execute().data or {}
            except Exception:
                # fallback لو الأعمدة الجديدة لسه مش مترحّلة
                with contextlib.suppress(Exception):
                    agent = db.table('employees').select(
                        'full_name, email, avatar_url').eq(
                        'id', o['agent_id']).single().execute().data or {}

        # تتبّع الفتح — أول فتح يبعت إشعار للموظف
        now = datetime.utcnow().isoformat()
        upd = {'last_viewed_at': now, 'view_count': (o.get('view_count') or 0) + 1}
        if not o.get('first_viewed_at'):
            upd['first_viewed_at'] = now
            if o.get('status') in ('sent', 'draft'):
                upd['status'] = 'viewed'
            with contextlib.suppress(Exception):
                _notify_employee(o['agent_id'],
                                 'العميل فتح العرض 👀',
                                 f"{o.get('client_name') or 'العميل'} فتح العرض: {o.get('title') or ''}")
        with contextlib.suppress(Exception):
            db.table('offers').update(upd).eq('id', o['id']).execute()

        return success_response({
            'offer': {
                'title': o.get('title'), 'note': o.get('note'),
                'client_name': o.get('client_name'),
                'discount_pct': o.get('discount_pct'), 'discount_note': o.get('discount_note'),
                'payment_plan': o.get('payment_plan') or [],
                'valid_until': o.get('valid_until'), 'expired': expired,
                'created_at': o.get('created_at'),
            },
            'items': [{
                'id': it['id'], 'snapshot': it.get('snapshot') or {},
                'custom_price': it.get('custom_price'),
                'client_response': it.get('client_response'),
                'is_offplan': bool(it.get('offplan_id')),
            } for it in items],
            'agent': agent,
            'company': _company_info(),
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/public/offer/<token>/respond', methods=['POST'])
def public_offer_respond(token):
    """رد العميل على عقار معيّن داخل العرض (مهتم / مش مهتم)."""
    if not _ip_rate_ok('offer_respond', max_per_min=30):
        return error_response('طلبات كتير — استنى شوية', 429)
    try:
        body = request.get_json() or {}
        item_id = body.get('item_id')
        resp = body.get('response')
        if resp not in ('interested', 'rejected'):
            return error_response('رد غير صالح', 400)
        o = db.table('offers').select('id, agent_id, client_name, title').eq(
            'token', token).single().execute().data
        if not o:
            return error_response('العرض غير موجود', 404)

        db.table('offer_items').update({
            'client_response': resp,
            'responded_at': datetime.utcnow().isoformat(),
            'client_comment': (body.get('comment') or None),
        }).eq('id', item_id).eq('offer_id', o['id']).execute()

        db.table('offers').update({
            'status': 'responded', 'updated_at': datetime.utcnow().isoformat(),
        }).eq('id', o['id']).execute()

        with contextlib.suppress(Exception):
            label = 'مهتم ✅' if resp == 'interested' else 'مش مهتم ❌'
            _notify_employee(o['agent_id'], f'رد العميل على العرض: {label}',
                             f"{o.get('client_name') or 'العميل'} — {o.get('title') or ''}")
        return success_response({'ok': True}, 'تم تسجيل ردك')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/external-sales', methods=['GET'])
@require_auth
def get_external_sales():
    try:
        search = request.args.get('search', '').strip()
        q = db.table('external_sales').select('*').order('created_at', desc=True).limit(200)
        if search:
            q = q.or_(f"name.ilike.%{search}%,phone.ilike.%{search}%,company_name.ilike.%{search}%")
        data = q.execute()
        return success_response({'external_sales': data.data or []})
    except Exception:
        return success_response({'external_sales': []})


@app.route('/api/external-sales', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_external_sales():
    try:
        body = request.get_json() or {}
        if not body.get('name'):
            return error_response('الاسم مطلوب')
        row = {
            'name': body['name'], 'phone': body.get('phone'), 'email': body.get('email'),
            'nationality': body.get('nationality'), 'id_number': body.get('id_number'),
            'company_name': body.get('company_name'), 'company_details': body.get('company_details'),
            'alsaeb_pct': body.get('alsaeb_pct'), 'sales_pct': body.get('sales_pct'),
            'notes': body.get('notes'), 'agent_id': request.user_id,
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('external_sales').insert(row).execute()
        return success_response({'external_sales': data.data[0] if data.data else {}}, 'created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/external-sales/<es_id>', methods=['GET'])
@require_auth
def get_external_sales_one(es_id):
    try:
        data = db.table('external_sales').select('*').eq('id', es_id).single().execute()
        return success_response({'external_sales': data.data or {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@app.route('/api/external-sales/<es_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_external_sales(es_id):
    try:
        body = request.get_json() or {}
        allowed = ['name', 'phone', 'email', 'nationality', 'id_number', 'company_name', 'company_details', 'alsaeb_pct', 'sales_pct', 'notes']
        updates = {k: v for k, v in body.items() if k in allowed}
        updates['updated_at'] = datetime.utcnow().isoformat()
        data = db.table('external_sales').update(updates).eq('id', es_id).execute()
        return success_response({'external_sales': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/external-sales/<es_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
def delete_external_sales(es_id):
    try:
        db.table('external_sales').delete().eq('id', es_id).execute()
        return success_response({}, 'تم الحذف')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/owners', methods=['GET'])
@require_auth
def get_owners():
    try:
        search = request.args.get('search', '').strip()
        otype = request.args.get('type')
        agent_id = request.args.get('agent_id')
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        q = db.table('owners').select('*, listings(count)', count='exact').order('created_at', desc=True)
        if search:
            q = q.or_(f"name.ilike.%{search}%,phone.ilike.%{search}%,email.ilike.%{search}%,company_name.ilike.%{search}%")
        if otype in ('individual', 'company'):
            q = q.eq('type', otype)
        if agent_id:
            q = q.eq('agent_id', agent_id)
        q = q.range((page - 1) * per_page, page * per_page - 1)
        data = q.execute()
        owners = data.data or []
        for o in owners:
            o['listings_count'] = o.get('listings', [{}])[0].get('count', 0) if o.get('listings') else 0
        return success_response({'owners': owners, 'total': getattr(data, 'count', None), 'page': page, 'per_page': per_page})
    except Exception:
        return success_response({'owners': [], 'total': 0})


@app.route('/api/owners', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_owner():
    try:
        body = request.get_json()
        if not body or not body.get('name'):
            return error_response('Name is required')
        row = {
            'name':         body['name'],
            'phone':        body.get('phone'),
            'email':        body.get('email'),
            'type':         body.get('type', 'individual'),
            'company_name': body.get('company_name'),
            'notes':        body.get('notes'),
            'agent_id':     request.user_id,
        }
        data = db.table('owners').insert(row).execute()
        return success_response({'owner': data.data[0] if data.data else {}}, 'Owner created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/owners/<owner_id>', methods=['GET'])
@require_auth
def get_owner(owner_id):
    try:
        data = db.table('owners').select('*, listings(count)').eq('id', owner_id).single().execute()
        owner = data.data or {}
        if owner:
            owner['listings_count'] = owner.get('listings', [{}])[0].get('count', 0) if owner.get('listings') else 0
            try:
                _props = db.table('listings').select('id, title, price, currency, city, status, listing_type, property_type').eq('owner_id', owner_id).order('created_at', desc=True).limit(50).execute()
                owner['properties'] = _props.data or []
            except Exception:
                owner['properties'] = []
            try:
                _txns = db.table('transactions').select('*').eq('owner_id', owner_id).order('created_at', desc=True).limit(50).execute()
                owner['transactions'] = _txns.data or []
            except Exception:
                owner['transactions'] = []
        return success_response({'owner': owner})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@app.route('/api/owners/<owner_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
def update_owner(owner_id):
    try:
        body = request.get_json()
        allowed = ['name', 'phone', 'email', 'type', 'company_name', 'nationality', 'notes', 'agent_id']
        updates = {k: v for k, v in body.items() if k in allowed}
        data = db.table('owners').update(updates).eq('id', owner_id).execute()
        return success_response({'owner': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/owners/<owner_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_owner', 'owner')
def delete_owner(owner_id):
    try:
        db.table('owners').delete().eq('id', owner_id).execute()
        return success_response({}, 'تم حذف المالك')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@app.route('/api/owners/import', methods=['POST'])
@check_role(['admin', 'manager'])
def import_owners():
    """استيراد ملاك من ملف Excel (.xlsx)
    الأعمدة المتوقعة: الاسم | الموبايل | الإيميل | النوع (فرد/شركة) | الجنسية | اسم الشركة | نوع العقار | ملاحظات
    """
    import openpyxl

    f = request.files.get('file')
    if not f or not f.filename.endswith(('.xlsx', '.xls')):
        return error_response('يرجى رفع ملف Excel (.xlsx)', 400)

    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
        ws = wb.active

        rows_list = list(ws.iter_rows(min_row=1, values_only=True))
        if len(rows_list) < 2:
            return error_response('الملف فاضي — لازم يكون فيه صف عناوين + بيانات', 400)

        # Map Arabic/English header names to DB fields
        header_map = {
            'الاسم': 'name', 'name': 'name', 'اسم المالك': 'name', 'owner name': 'name',
            'الموبايل': 'phone', 'phone': 'phone', 'رقم الموبايل': 'phone', 'الهاتف': 'phone', 'mobile': 'phone',
            'الإيميل': 'email', 'email': 'email', 'البريد': 'email', 'الايميل': 'email',
            'النوع': 'type', 'type': 'type', 'نوع المالك': 'type',
            'الجنسية': 'nationality', 'nationality': 'nationality',
            'اسم الشركة': 'company_name', 'company': 'company_name', 'company name': 'company_name', 'الشركة': 'company_name',
            'نوع العقار': 'property_type', 'property type': 'property_type', 'نوع الملكية': 'property_type',
            'ملاحظات': 'notes', 'notes': 'notes',
        }

        # Parse header row
        raw_headers = [str(h).strip().lower() if h else '' for h in rows_list[0]]
        col_map = {}
        for i, h in enumerate(raw_headers):
            if h in header_map:
                col_map[i] = header_map[h]

        if 'name' not in col_map.values():
            return error_response('الملف لازم يحتوي على عمود "الاسم" أو "name"', 400)

        # Type value normalization
        type_map = {
            'فرد': 'individual', 'individual': 'individual', 'شخص': 'individual',
            'شركة': 'company', 'company': 'company',
        }

        created = 0
        skipped = 0
        errors = []

        for row_idx, row in enumerate(rows_list[1:], start=2):
            parsed = {}
            for col_idx, field in col_map.items():
                val = row[col_idx] if col_idx < len(row) else None
                if val is not None:
                    parsed[field] = str(val).strip()

            name = parsed.get('name', '').strip()
            if not name:
                skipped += 1
                continue

            # Normalize type
            raw_type = parsed.get('type', '').strip().lower()
            owner_type = type_map.get(raw_type, 'individual')

            # Build notes — include property_type in notes if provided
            notes_parts = []
            if parsed.get('property_type'):
                notes_parts.append(f"نوع العقار: {parsed['property_type']}")
            if parsed.get('notes'):
                notes_parts.append(parsed['notes'])

            owner_row = {
                'name':         name,
                'phone':        parsed.get('phone', ''),
                'email':        parsed.get('email', ''),
                'type':         owner_type,
                'nationality':  parsed.get('nationality', ''),
                'company_name': parsed.get('company_name', ''),
                'notes':        ' | '.join(notes_parts) if notes_parts else '',
                'agent_id':     request.user_id,
            }

            try:
                db.table('owners').insert(owner_row).execute()
                created += 1
            except Exception as e:
                errors.append(f'صف {row_idx}: {str(e)[:80]}')

        wb.close()
        msg = f'تم استيراد {created} مالك'
        if skipped:
            msg += f'، تم تخطي {skipped} صف فاضي'
        if errors:
            msg += f'، {len(errors)} خطأ'

        return success_response({
            'created': created,
            'skipped': skipped,
            'errors': errors[:10],
        }, msg)

    except Exception as e:
        return error_response(f'خطأ في قراءة الملف: {str(e)}', 400)


@app.route('/api/owners/template')
@require_auth
def owners_template():
    """تحميل نموذج Excel لاستيراد الملاك"""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'الملاك'
    ws.sheet_view.rightToLeft = True

    headers = ['الاسم', 'الموبايل', 'الإيميل', 'النوع', 'الجنسية', 'اسم الشركة', 'نوع العقار', 'ملاحظات']
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='3B82F6', end_color='3B82F6', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin'),
    )

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='right')
        cell.border = thin_border

    # Sample rows
    samples = [
        ['أحمد محمد', '0501234567', 'ahmed@email.com', 'فرد', 'إماراتي', '', 'فيلا', 'عميل VIP'],
        ['شركة النخيل', '0441234567', 'info@nakheel.ae', 'شركة', '', 'شركة النخيل العقارية', 'برج سكني', ''],
        ['سارة أحمد', '0551234567', '', 'فرد', 'مصري', '', 'استوديو', ''],
    ]
    for r_idx, sample in enumerate(samples, 2):
        for c_idx, val in enumerate(sample, 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.alignment = Alignment(horizontal='right')
            cell.border = thin_border

    # Column widths
    widths = [20, 16, 25, 10, 12, 22, 15, 25]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # Notes row
    ws.cell(row=6, column=1, value='ملاحظات:').font = Font(bold=True, color='EF4444')
    ws.cell(row=7, column=1, value='• عمود "الاسم" مطلوب — الباقي اختياري')
    ws.cell(row=8, column=1, value='• النوع: فرد أو شركة')
    ws.cell(row=9, column=1, value='• نوع العقار: فيلا، شقة، استوديو، مكتب، أرض، بنتهاوس، تاون هاوس، برج سكني')
    ws.cell(row=10, column=1, value='• امسح الصفوف التجريبية قبل الاستيراد')

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    wb.close()

    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='owners_template.xlsx',
    )


# ==================== OFF-PLAN PROJECTS ====================

@app.route('/api/developers', methods=['GET'])
@require_auth
def get_developers():
    try:
        q = db.table('developers').select('*').order('name')
        search = request.args.get('search', '').strip()
        if search:
            q = q.ilike('name', f'%{search}%')
        return success_response({'developers': q.execute().data})
    except Exception:
        return success_response({'developers': []})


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
            q = q.or_(f"name.ilike.%{search}%,developer.ilike.%{search}%,location.ilike.%{search}%")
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


# ==================== TRANSACTIONS & COMMISSIONS ====================

@app.route('/api/offplan/<project_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_offplan', 'offplan')
def delete_offplan(project_id):
    try:
        db.table('offplan_projects').delete().eq('id', project_id).execute()
        return success_response({}, 'تم حذف المشروع')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@app.route('/api/transactions', methods=['GET'])
@require_auth
def get_transactions():
    try:
        status = request.args.get('status')
        search = request.args.get('search', '').strip()
        q = db.table('transactions').select(
            '*, listings(title), leads(name, phone), owners(name), agents:employees!transactions_agent_id_fkey(full_name)'
        ).order('created_at', desc=True).limit(100)
        if status:
            q = q.eq('status', status)
        if search:
            q = q.or_(f"transaction_type.ilike.%{search}%,notes.ilike.%{search}%")
        data = q.execute()
        txns = data.data or []

        # Summary
        total_amount = sum(float(t.get('amount', 0) or 0) for t in txns)
        total_commission = sum(float(t.get('commission_amount', 0) or 0) for t in txns)
        pending_count = sum(1 for t in txns if t.get('status') == 'pending')

        return success_response({
            'transactions': txns,
            'summary': {
                'total_count': len(txns),
                'total_amount': total_amount,
                'total_commission': total_commission,
                'pending_count': pending_count,
            },
        })
    except Exception:
        return success_response({
            'transactions': [],
            'summary': {'total_count': 0, 'total_amount': 0, 'total_commission': 0, 'pending_count': 0},
        })


def _compute_partner_split(user_id, lead_id, commission):
    """يقسّم العمولة لو الصفقة على ليد متشارك مع شريك (بالنسبة المتفق عليها)."""
    try:
        if not lead_id or not commission or commission <= 0:
            return None
        res = db.table('partnerships').select('*').eq('status', 'active').execute()
        p = None
        for r in (res.data or []):
            if user_id in (r.get('requester_id'), r.get('partner_id')):
                p = r
                break
        if not p:
            return None
        if not p.get('share_all'):
            sh = db.table('shared_leads').select('id').eq('partnership_id', p['id']).eq('lead_id', lead_id).execute()
            if not sh.data:
                return None
        if user_id == p['requester_id']:
            a_pct, pt_pct, pid = float(p['requester_share']), float(p['partner_share']), p['partner_id']
        else:
            a_pct, pt_pct, pid = float(p['partner_share']), float(p['requester_share']), p['requester_id']
        return {'partnership_id': p['id'], 'partner_id': pid,
                'agent_commission': round(commission * a_pct / 100, 2),
                'partner_commission': round(commission * pt_pct / 100, 2)}
    except Exception:
        return None


@app.route('/api/transactions', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def create_transaction():
    try:
        body = request.get_json()
        amount = body.get('amount', 0)
        commission_rate = body.get('commission_rate', 2)
        row = {
            'listing_id':      body.get('listing_id'),
            'lead_id':         body.get('lead_id'),
            'agent_id':        body.get('agent_id') or request.user_id,
            'type':            body.get('type', 'sale'),
            'amount':          amount,
            'commission_rate':  commission_rate,
            'commission_amount': body.get('commission_amount', amount * commission_rate / 100),
            'notes':           body.get('notes'),
            # ─── Property details ───
            'property_type':       body.get('property_type'),
            'property_title':      body.get('property_title'),
            'property_address':    body.get('property_address'),
            'property_size':       body.get('property_size'),
            'property_bedrooms':   body.get('property_bedrooms'),
            'property_bathrooms':  body.get('property_bathrooms'),
            'property_furnished':  body.get('property_furnished'),
            'property_emirate':    body.get('property_emirate'),
            # ─── Party details (owner/buyer/tenant) ───
            'party_role':        body.get('party_role'),
            'party_name':        body.get('party_name'),
            'party_phone':       body.get('party_phone'),
            'party_email':       body.get('party_email'),
            'party_id_number':   body.get('party_id_number'),
            'party_nationality': body.get('party_nationality'),
            'party2_role':        body.get('party2_role'),
            'party2_name':        body.get('party2_name'),
            'party2_phone':       body.get('party2_phone'),
            'party2_email':       body.get('party2_email'),
            'party2_id_number':   body.get('party2_id_number'),
            'party2_nationality': body.get('party2_nationality'),
            'external_sales_id':  body.get('external_sales_id'),
            # ─── Broker company details ───
            'broker_company':           body.get('broker_company'),
            'broker_agent_name':        body.get('broker_agent_name'),
            'broker_phone':             body.get('broker_phone'),
            'broker_email':             body.get('broker_email'),
            'broker_license':           body.get('broker_license'),
            'broker_commission_split':  body.get('broker_commission_split'),
            'agent_commission_pct':     body.get('agent_commission_pct'),
            'company_commission_pct':   body.get('company_commission_pct'),
            # ─── Collection / payment (التحصيل) ───
            'payment_status':   body.get('payment_status'),
            'due_date':         body.get('due_date'),
            'collected_amount': body.get('collected_amount'),
            'collected_date':   body.get('collected_date'),
            'payment_method':   body.get('payment_method'),
        }
        # Strip None values so we don't overwrite defaults
        row = {k: v for k, v in row.items() if v is not None}
        # Auto-set owner from listing
        if body.get('listing_id'):
            try:
                listing = db.table('listings').select('owner_id').eq('id', body['listing_id']).single().execute()
                if listing.data:
                    row['owner_id'] = listing.data.get('owner_id')
            except Exception:
                pass
        # ── تقسيم العمولة تلقائياً لو الصفقة على ليد متشارك مع شريك ──
        try:
            _cs = _compute_partner_split(request.user_id, body.get('lead_id'), float(row.get('commission_amount') or 0))
            if _cs:
                row['partnership_id'] = _cs['partnership_id']
                row['partner_id'] = _cs['partner_id']
                row['agent_commission'] = _cs['agent_commission']
                row['partner_commission'] = _cs['partner_commission']
        except Exception:
            pass
        data = db.table('transactions').insert(row).execute()
        return success_response({'transaction': data.data[0] if data.data else {}}, 'Transaction created', 201)
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/transactions/<txn_id>', methods=['GET'])
@require_auth
def get_transaction(txn_id):
    try:
        data = db.table('transactions').select('*, listings(title), leads(name)').eq('id', txn_id).single().execute()
        return success_response({'transaction': data.data or {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 404)


@app.route('/api/transactions/<txn_id>', methods=['PATCH'])
@check_role(['admin', 'manager', 'sales_agent'])
@audit_log('transaction_update', 'transaction')
def update_transaction(txn_id):
    """Update transaction details — property, party, broker, etc."""
    try:
        body = request.get_json() or {}
        allowed_keys = {
            'type', 'amount', 'commission_rate', 'commission_amount', 'status', 'agent_commission_pct', 'company_commission_pct', 'agent_id',
            'contract_date', 'completion_date', 'notes',
            'property_type', 'property_title', 'property_address', 'property_size',
            'property_bedrooms', 'property_bathrooms', 'property_furnished', 'property_emirate',
            'party_role', 'party_name', 'party_phone', 'party_email',
            'party_id_number', 'party_nationality',
            'party2_role', 'party2_name', 'party2_phone', 'party2_email',
            'party2_id_number', 'party2_nationality', 'external_sales_id',
            'broker_company', 'broker_agent_name', 'broker_phone', 'broker_email',
            'broker_license', 'broker_commission_split',
            'payment_status', 'due_date', 'collected_amount', 'collected_date', 'payment_method',
        }
        row = {k: v for k, v in body.items() if k in allowed_keys}
        row['updated_at'] = datetime.utcnow().isoformat()
        if not row:
            return error_response('لا توجد حقول للتحديث', 400)
        data = db.table('transactions').update(row).eq('id', txn_id).execute()
        return success_response({'transaction': data.data[0] if data.data else {}}, 'تم التحديث')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/transactions/<txn_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_transaction', 'transaction')
def delete_transaction(txn_id):
    try:
        db.table('transactions').delete().eq('id', txn_id).execute()
        return success_response({}, 'تم حذف العملية')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)

@app.route('/api/transactions/<txn_id>/approve', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('approve_transaction', 'transaction')
def approve_transaction(txn_id):
    try:
        data = db.table('transactions').update({
            'status': 'approved',
            'approved_by': request.user_id,
            'approved_at': datetime.utcnow().isoformat(),
        }).eq('id', txn_id).execute()
        return success_response({'transaction': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/transactions/<txn_id>/collect', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('collect_transaction', 'transaction')
def collect_transaction(txn_id):
    """تسجيل تحصيل عملية (كليًا أو جزئيًا)."""
    try:
        from datetime import date
        body = request.get_json() or {}
        cur = db.table('transactions').select('commission_amount, collected_amount').eq('id', txn_id).single().execute()
        commission = float((cur.data or {}).get('commission_amount') or 0)
        add = body.get('amount')
        collected = float(add) if add is not None else commission
        prev = float((cur.data or {}).get('collected_amount') or 0)
        total_collected = round(prev + collected, 2) if body.get('add_to_previous') else round(collected, 2)
        status = 'collected' if (commission > 0 and total_collected >= commission) else ('partial' if total_collected > 0 else 'due')
        row = {
            'collected_amount': total_collected,
            'collected_date': body.get('collected_date') or date.today().isoformat(),
            'payment_status': status,
            'payment_method': body.get('payment_method'),
            'updated_at': datetime.utcnow().isoformat(),
        }
        row = {k: v for k, v in row.items() if v is not None}
        data = db.table('transactions').update(row).eq('id', txn_id).execute()
        return success_response({'transaction': data.data[0] if data.data else {}}, 'تم تسجيل التحصيل')
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/accounts/overview', methods=['GET'])
@require_auth
def accounts_overview():
    """لوحة الحسابات الشاملة: إيراد، تحصيل، مستحق، متأخر، مصروفات، صافي ربح،
    اتجاه شهري، عمولات لكل موظف، وعائد لكل مصدر (ROI)."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        from collections import defaultdict
        from datetime import date
        today = date.today().isoformat()
        tx = db.table('transactions').select(
            'amount, commission_amount, status, payment_status, collected_amount, due_date, '
            'created_at, agent_id, lead_id, '
            'agents:employees!transactions_agent_id_fkey(full_name), leads(source)'
        ).limit(5000).execute().data or []

        revenue = collected = outstanding = overdue_amt = deal_volume = 0.0
        overdue_cnt = pending_cnt = 0
        rev_m = defaultdict(float); col_m = defaultdict(float)
        by_agent = defaultdict(lambda: {'name': '—', 'deals': 0, 'commission': 0.0, 'collected': 0.0})
        by_source = defaultdict(lambda: {'commission': 0.0, 'deals': 0})

        for t in tx:
            st = t.get('status'); comm = float(t.get('commission_amount') or 0)
            coll = float(t.get('collected_amount') or 0)
            pstat = t.get('payment_status') or 'due'
            if t.get('status') == 'pending':
                pending_cnt += 1
            if st in ('approved', 'completed'):
                revenue += comm; deal_volume += float(t.get('amount') or 0)
                mo = (t.get('created_at') or '')[:7]
                if mo:
                    rev_m[mo] += comm
                    if coll:
                        col_m[mo] += coll
                collected += coll
                rem = max(comm - coll, 0)
                if pstat != 'collected' and rem > 0:
                    outstanding += rem
                    if t.get('due_date') and str(t['due_date']) < today:
                        overdue_amt += rem; overdue_cnt += 1
                aid = t.get('agent_id') or 'none'
                a = by_agent[aid]
                a['name'] = (t.get('agents') or {}).get('full_name') or '—'
                a['deals'] += 1; a['commission'] += comm; a['collected'] += coll
                src = ((t.get('leads') or {}).get('source')) or 'غير محدد'
                by_source[src]['commission'] += comm; by_source[src]['deals'] += 1

        # المصروفات
        exp_rows = db.table('expenses').select('amount, expense_date, category').limit(5000).execute().data or []
        expenses_total = 0.0; exp_m = defaultdict(float); exp_by_cat = defaultdict(float)
        for e in exp_rows:
            a = float(e.get('amount') or 0); expenses_total += a
            mo = str(e.get('expense_date') or '')[:7]
            if mo:
                exp_m[mo] += a
            exp_by_cat[e.get('category') or 'other'] += a

        # إنفاق الإعلانات لحساب ROI لكل مصدر
        ad_spend = 0.0
        with contextlib.suppress(Exception):
            for c in (db.table('ad_campaigns').select('spent').limit(2000).execute().data or []):
                ad_spend += float(c.get('spent') or 0)

        months = sorted(set(list(rev_m) + list(col_m) + list(exp_m)))[-6:]
        monthly = [{
            'month': m, 'revenue': round(rev_m.get(m, 0), 2),
            'collected': round(col_m.get(m, 0), 2), 'expenses': round(exp_m.get(m, 0), 2),
        } for m in months]

        agents = sorted(
            [{'agent_id': k, **v, 'commission': round(v['commission'], 2), 'collected': round(v['collected'], 2)}
             for k, v in by_agent.items()],
            key=lambda x: x['commission'], reverse=True)
        sources = sorted(
            [{'source': k, 'commission': round(v['commission'], 2), 'deals': v['deals']}
             for k, v in by_source.items()],
            key=lambda x: x['commission'], reverse=True)

        return success_response({
            'kpis': {
                'revenue': round(revenue, 2),
                'collected': round(collected, 2),
                'outstanding': round(outstanding, 2),
                'overdue_amount': round(overdue_amt, 2),
                'overdue_count': overdue_cnt,
                'expenses': round(expenses_total, 2),
                'net_profit': round(collected - expenses_total, 2),
                'deal_volume': round(deal_volume, 2),
                'pending_count': pending_cnt,
                'ad_spend': round(ad_spend, 2),
                'roi': round(((revenue - ad_spend) / ad_spend * 100), 1) if ad_spend > 0 else None,
            },
            'monthly': monthly,
            'by_agent': agents,
            'by_source': sources,
            'expenses_by_category': exp_by_cat,
        })
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/accounts/transactions.csv', methods=['GET'])
@require_auth
def accounts_export_csv():
    """تصدير العمليات المالية CSV."""
    if not _can_view_accounts():
        return error_response('غير مصرّح', 403)
    try:
        import csv
        import io
        rows = db.table('transactions').select(
            'created_at, type, amount, commission_amount, commission_rate, status, '
            'payment_status, collected_amount, due_date, collected_date, '
            'agents:employees!transactions_agent_id_fkey(full_name), leads(name)'
        ).order('created_at', desc=True).limit(5000).execute().data or []
        buf = io.StringIO()
        buf.write('﻿')  # BOM عشان Excel يقرأ العربي صح
        w = csv.writer(buf)
        w.writerow(['التاريخ', 'النوع', 'المبلغ', 'العمولة', 'النسبة%', 'حالة الصفقة',
                    'حالة التحصيل', 'المحصّل', 'تاريخ الاستحقاق', 'تاريخ التحصيل', 'الموظف', 'العميل'])
        for t in rows:
            w.writerow([
                (t.get('created_at') or '')[:10], t.get('type') or '', t.get('amount') or 0,
                t.get('commission_amount') or 0, t.get('commission_rate') or 0, t.get('status') or '',
                t.get('payment_status') or '', t.get('collected_amount') or 0,
                t.get('due_date') or '', t.get('collected_date') or '',
                (t.get('agents') or {}).get('full_name') or '', (t.get('leads') or {}).get('name') or '',
            ])
        from flask import Response
        return Response(buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=transactions.csv'})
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
        with contextlib.suppress(Exception):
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


@app.route('/api/workflows/<wf_id>/approve', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('approve_workflow', 'workflow')
def approve_workflow(wf_id):
    try:
        data = db.table('workflows').update({
            'status': 'approved',
            'approved_by': request.user_id,
            'responded_at': datetime.utcnow().isoformat(),
        }).eq('id', wf_id).execute()
        return success_response({'workflow': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


@app.route('/api/workflows/<wf_id>/reject', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('reject_workflow', 'workflow')
def reject_workflow(wf_id):
    try:
        body = request.get_json(silent=True) or {}
        data = db.table('workflows').update({
            'status': 'rejected',
            'approved_by': request.user_id,
            'responded_at': datetime.utcnow().isoformat(),
            'response_notes': body.get('notes', ''),
        }).eq('id', wf_id).execute()
        return success_response({'workflow': data.data[0] if data.data else {}})
    except Exception as e:
        return error_response(f'خطأ: {str(e)}', 500)


# ==================== KPI INSIGHTS ====================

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
            team = db.table('employees').select('full_name, total_deals, total_xp').eq('role', 'agent').order('total_deals', desc=True).limit(10).execute()
            team_performance = [{'name': t['full_name'], 'deals': t.get('total_deals', 0)} for t in (team.data or [])]
        except Exception:
            team_performance = []

        # KPI Targets
        try:
            targets = db.table('kpi_targets').select('*').eq('period', 'monthly').execute()
            targets_data = targets.data or []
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
@require_auth
def get_custom_field_values(entity_id):
    try:
        data = db.table('custom_field_values').select('*, custom_fields(*)').eq('entity_id', entity_id).execute()
        return success_response({'values': data.data})
    except Exception:
        return success_response({'values': []})


@app.route('/api/custom-fields/values/<entity_id>', methods=['POST'])
@require_auth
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
                pass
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
    with contextlib.suppress(Exception):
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
            with contextlib.suppress(Exception):
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': request.user_id,
                    'p_xp': xp,
                    'p_coins': xp // 2,
                    'p_reason': 'hot_lead_claimed',
                }).execute()
            with contextlib.suppress(Exception):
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
                with contextlib.suppress(Exception):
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


# ==================== POWER HOURS (Manager Events) ====================

@app.route('/api/power-hours/activate', methods=['POST'])
@check_role(['admin', 'manager'])
def activate_power_hour():
    """Manager activates a Power Hour event (happy_hour, lightning_round, sniper_mode)."""
    data = request.json or {}
    ph_type = data.get('type', 'happy_hour')
    duration = data.get('duration', 60)  # minutes

    if ph_type not in ('happy_hour', 'lightning_round', 'sniper_mode'):
        return error_response('Invalid type. Use: happy_hour, lightning_round, sniper_mode', 400)

    multiplier = {'happy_hour': 2, 'lightning_round': 1.5, 'sniper_mode': 1}.get(ph_type, 2)
    ends_at = (datetime.utcnow() + timedelta(minutes=duration)).isoformat()

    try:
        # Deactivate any existing active power hour
        with contextlib.suppress(Exception):
            db.table('power_hours').update({'is_active': False}).eq('is_active', True).execute()

        row = db.table('power_hours').insert({
            'type': ph_type,
            'multiplier': multiplier,
            'duration': duration,
            'started_by': request.user_id,
            'ends_at': ends_at,
            'is_active': True,
        }).execute()
        return success_response({'power_hour': row.data, 'ends_at': ends_at, 'type': ph_type})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/power-hours/active', methods=['GET'])
@require_auth
def get_active_power_hour():
    """Get currently active Power Hour (if any)."""
    try:
        now = datetime.utcnow().isoformat()
        res = db.table('power_hours').select('*') \
            .eq('is_active', True) \
            .gte('ends_at', now) \
            .order('started_at', desc=True) \
            .limit(1).execute()
        active = (res.data or [None])[0]
        return success_response({'power_hour': active})
    except Exception:
        return success_response({'power_hour': None})


# ==================== DAILY HIGHLIGHTS ====================

@app.route('/api/daily-highlights/generate', methods=['POST'])
@check_role(['admin', 'manager'])
def generate_daily_highlights():
    """Generate end-of-day highlights cinematic data."""
    try:
        result = db.rpc('generate_daily_highlights', {
            'p_admin_id': request.user_id,
        }).execute()
        return success_response(result.data or {})
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/daily-highlights/latest', methods=['GET'])
@require_auth
def get_latest_highlights():
    """Get the latest daily highlights."""
    try:
        res = db.table('daily_highlights').select('*') \
            .order('highlight_date', desc=True) \
            .limit(1).execute()
        highlights = (res.data or [None])[0]
        return success_response({'highlights': highlights})
    except Exception:
        return success_response({'highlights': None})


# ==================== BREAK ROOM ====================

@app.route('/api/breakroom/coffee', methods=['POST'])
@require_auth
def breakroom_coffee():
    """Coffee machine: instant +30 stamina (player must be on break, 10-min cooldown client-side)."""
    try:
        result = db.rpc('regen_stamina', {
            'p_employee_id': request.user_id,
            'p_amount': 30,
        }).execute()
        return success_response(result.data, 'قهوة! طاقة +30 ☕')
    except Exception:
        return success_response({'stamina': 100, 'regen': 30}, 'قهوة!')


@app.route('/api/breakroom/minigame', methods=['POST'])
@require_auth
def breakroom_minigame():
    """Award small XP for completing break room mini-game (reaction time)."""
    data = request.json or {}
    score = data.get('score', 0)
    xp = min(10, max(2, score // 100))  # 2-10 XP based on score
    try:
        multiplier = get_power_hour_multiplier()
        xp = int(xp * multiplier)
        db.rpc('award_xp_and_coins', {
            'p_employee_id': request.user_id,
            'p_xp': xp,
            'p_coins': 1,
            'p_reason': 'minigame',
            'p_ref_type': 'action',
        }).execute()
        db.table('actions_log').insert({
            'employee_id': request.user_id,
            'action': 'minigame',
            'xp_earned': xp,
            'coins_earned': 1,
            'details': {'score': score},
        }).execute()
    except Exception:
        pass
    return success_response({'xp': xp, 'coins': 1}, f'ميني جيم! +{xp} XP')


# ==================== STORY MODE ====================

STORY_MILESTONES = [
    {'id': 0, 'xp': 0, 'ch': 'Chapter 0', 'title': 'The Rookie'},
    {'id': 1, 'xp': 100, 'ch': 'Chapter 1', 'title': 'First Contact'},
    {'id': 2, 'xp': 300, 'ch': 'Chapter 2', 'title': 'The Caller'},
    {'id': 3, 'xp': 600, 'ch': 'Chapter 3', 'title': 'The Hunter'},
    {'id': 4, 'xp': 1000, 'ch': 'Chapter 4', 'title': 'Face to Face'},
    {'id': 5, 'xp': 1500, 'ch': 'Chapter 5', 'title': 'First Blood'},
    {'id': 6, 'xp': 2200, 'ch': 'Chapter 6', 'title': 'The Machine'},
    {'id': 7, 'xp': 3000, 'ch': 'Chapter 7', 'title': 'The Persuader'},
    {'id': 8, 'xp': 4000, 'ch': 'Chapter 8', 'title': 'Rising Star'},
    {'id': 9, 'xp': 5000, 'ch': 'Chapter 9', 'title': 'The Negotiator'},
    {'id': 10, 'xp': 6500, 'ch': 'Chapter 10', 'title': 'The Obelisk'},
    {'id': 11, 'xp': 8000, 'ch': 'Chapter 11', 'title': 'The Sniper'},
    {'id': 12, 'xp': 10000, 'ch': 'Chapter 12', 'title': 'Elite Access'},
    {'id': 13, 'xp': 12500, 'ch': 'Chapter 13', 'title': "Legend's Gate"},
    {'id': 14, 'xp': 15000, 'ch': 'Chapter 14', 'title': 'The Millionaire'},
    {'id': 15, 'xp': 18000, 'ch': 'Chapter 15', 'title': 'The Mentor'},
    {'id': 16, 'xp': 22000, 'ch': 'Chapter 16', 'title': 'Commander'},
    {'id': 17, 'xp': 27000, 'ch': 'Chapter 17', 'title': 'Champion'},
    {'id': 18, 'xp': 35000, 'ch': 'Chapter 18', 'title': 'The Samurai'},
    {'id': 19, 'xp': 50000, 'ch': 'Chapter 19', 'title': 'The Legend'},
]


@app.route('/api/story/progress', methods=['GET'])
@require_auth
def story_progress():
    """Returns player's story mode progress — current chapter + unlocked milestones."""
    try:
        emp = db.table('employees').select('total_xp, level').eq(
            'id', request.user_id).single().execute()
        xp = (emp.data or {}).get('total_xp', 0)
        current = 0
        for m in reversed(STORY_MILESTONES):
            if xp >= m['xp']:
                current = m['id']
                break
        return success_response({
            'current_chapter': current,
            'total_chapters': len(STORY_MILESTONES),
            'milestones': [
                {**m, 'unlocked': xp >= m['xp']} for m in STORY_MILESTONES
            ],
        })
    except Exception:
        return success_response({'current_chapter': 0, 'total_chapters': 20, 'milestones': []})


# ==================== CEO VISITS ====================

@app.route('/api/ceo-visit/start', methods=['POST'])
@check_role(['admin'])
def start_ceo_visit():
    """Start a CEO visit event — 3x multiplier stored in power_hours table."""
    data = request.json or {}
    duration = data.get('duration', 30)
    ends_at = (datetime.utcnow() + timedelta(minutes=duration)).isoformat()
    try:
        db.table('power_hours').insert({
            'type': 'ceo_visit',
            'multiplier': 3.0,
            'started_by': request.user_id,
            'ends_at': ends_at,
            'is_active': True,
        }).execute()
        return success_response({
            'type': 'ceo_visit', 'duration': duration, 'multiplier': 3.0,
        }, 'CEO في المكتب! 🕴️')
    except Exception:
        return success_response({
            'type': 'ceo_visit', 'duration': duration,
        }, 'CEO visit started')


@app.route('/api/ceo-visit/active', methods=['GET'])
@require_auth
def get_active_ceo_visit():
    """Returns currently active CEO visit (if any)."""
    try:
        result = db.table('power_hours').select('*') \
            .eq('type', 'ceo_visit').eq('is_active', True).execute()
        visit = result.data[0] if result.data else None
        return success_response({'visit': visit})
    except Exception:
        return success_response({'visit': None})


# ==================== SQUADS ====================

@app.route('/api/squads/create', methods=['POST'])
@require_auth
def create_squad():
    """Create a squad (max 4 members, named by creator)."""
    data = request.json or {}
    name = data.get('name', '').strip()
    if not name:
        return error_response('اسم السكواد مطلوب', 400)
    try:
        squad = db.table('teams').insert({
            'name': name,
            'manager_id': request.user_id,
        }).execute()
        # Add creator as member
        db.table('employees').update({
            'team_id': squad.data[0]['id'],
        }).eq('id', request.user_id).execute()
        return success_response(squad.data[0], 'سكواد جديد! 🤝')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/squads/join', methods=['POST'])
@require_auth
def join_squad():
    """Join an existing squad (max 4 members)."""
    data = request.json or {}
    squad_id = data.get('squad_id')
    if not squad_id:
        return error_response('squad_id مطلوب', 400)
    try:
        # Check squad size (max 4)
        members = db.table('employees').select('id', count='exact') \
            .eq('team_id', squad_id).execute()
        if members.count and members.count >= 4:
            return error_response('السكواد ممتلئ (حد أقصى 4)', 400)
        db.table('employees').update({
            'team_id': squad_id,
        }).eq('id', request.user_id).execute()
        return success_response({'squad_id': squad_id}, 'انضممت للسكواد! 🎯')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/squads', methods=['GET'])
@require_auth
def list_squads():
    """List all squads with member details."""
    try:
        squads = db.table('teams').select(
            '*, employees(id, name, level, total_xp)'
        ).execute()
        return success_response({'squads': squads.data})
    except Exception:
        return success_response({'squads': []})


@app.route('/api/squads/my', methods=['GET'])
@require_auth
def my_squad():
    """Get my squad details + members + combined stats."""
    try:
        emp = db.table('employees').select('team_id') \
            .eq('id', request.user_id).single().execute()
        if not emp.data or not emp.data.get('team_id'):
            return success_response({'squad': None})
        tid = emp.data['team_id']
        squad = db.table('teams').select(
            '*, employees(id, name, level, total_xp, avatar_color, status)'
        ).eq('id', tid).single().execute()
        return success_response({'squad': squad.data})
    except Exception:
        return success_response({'squad': None})


@app.route('/api/squads/leave', methods=['POST'])
@require_auth
def leave_squad():
    """Leave current squad."""
    try:
        db.table('employees').update({
            'team_id': None,
        }).eq('id', request.user_id).execute()
        return success_response({}, 'خرجت من السكواد')
    except Exception:
        return success_response({})


# ==================== PARTNERSHIPS (شراكة بين موظفين) ====================
# شراكة peer-to-peer: موظف يدعو موظف تاني، التاني يقبل — من غير مدير.
# تقسيم عمولة متفق عليه + مشاركة ليدز (يدوي ليد-ليد أو سويتش "شارك الكل").

def _emp_role(uid):
    try:
        e = db.table('employees').select('role').eq('id', uid).single().execute()
        return (e.data or {}).get('role')
    except Exception:
        return None


def _my_active_partnership(uid):
    """يرجّع شراكة الموظف النشطة أو المعلّقة (لو موجودة) — هو طرف فيها."""
    try:
        res = db.table('partnerships').select('*') \
            .or_(f'requester_id.eq.{uid},partner_id.eq.{uid}') \
            .in_('status', ['pending', 'active']).execute()
        return (res.data or [None])[0]
    except Exception:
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
            pass
        if p:
            out['partnership'] = p
            out['i_am'] = 'requester' if p['requester_id'] == uid else 'partner'
            other_id = p['partner_id'] if p['requester_id'] == uid else p['requester_id']
            try:
                o = db.table('employees').select('id, full_name, email, role').eq('id', other_id).single().execute()
                out['partner'] = o.data
            except Exception:
                pass
            try:
                c = db.table('shared_leads').select('id', count='exact').eq('partnership_id', p['id']).execute()
                out['shared_count'] = c.count or 0
            except Exception:
                pass
        return success_response(out)
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/partnerships/invite', methods=['POST'])
@require_auth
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
        with contextlib.suppress(Exception):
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
        with contextlib.suppress(Exception):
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
        with contextlib.suppress(Exception):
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


# ==================== MAP REWARDS (AL SAEB Tower) ====================
#
# Server-authoritative milestone + skill-branch rewards for /map.
# The MILESTONES array in templates/map.html is the visual mirror; this dict
# is the trust boundary — client-supplied reward values are never honored.

MAP_MILESTONES = [
    {'idx': 0, 'key': 'deira',           'xp_req': 0,     'reward_xp': 0,    'reward_coins': 0},
    {'idx': 1, 'key': 'bur_dubai',       'xp_req': 200,   'reward_xp': 50,   'reward_coins': 25},
    {'idx': 2, 'key': 'karama',          'xp_req': 500,   'reward_xp': 100,  'reward_coins': 50},
    {'idx': 3, 'key': 'al_quoz',         'xp_req': 1000,  'reward_xp': 150,  'reward_coins': 75},
    {'idx': 4, 'key': 'business_bay',    'xp_req': 2000,  'reward_xp': 250,  'reward_coins': 150},
    {'idx': 5, 'key': 'dubai_marina',    'xp_req': 3500,  'reward_xp': 400,  'reward_coins': 250},
    {'idx': 6, 'key': 'downtown_dubai',  'xp_req': 5500,  'reward_xp': 600,  'reward_coins': 400},
    {'idx': 7, 'key': 'jbr',             'xp_req': 8000,  'reward_xp': 800,  'reward_coins': 600},
    {'idx': 8, 'key': 'palm_jumeirah',   'xp_req': 11000, 'reward_xp': 1000, 'reward_coins': 1000},
    {'idx': 9, 'key': 'burj_khalifa',    'xp_req': 15000, 'reward_xp': 2000, 'reward_coins': 2500},
]

MAP_BRANCH_DEFAULTS = {
    'calls':     {'target': 10, 'xp': 150,  'coins': 50},
    'whatsapp':  {'target': 50, 'xp': 250,  'coins': 100},
    'meetings':  {'target': 20, 'xp': 400,  'coins': 200},
    'big_deals': {'target': 1,  'xp': 1000, 'coins': 500},
}
MAP_BRANCH_KEYS = tuple(MAP_BRANCH_DEFAULTS.keys())


def _branch_view(key, row):
    """Project a branch_progress row (or absent row) to the API shape."""
    d = MAP_BRANCH_DEFAULTS[key]
    if not row:
        return {
            'branch_key': key, 'current': 0, 'target': d['target'],
            'xp_reward': d['xp'], 'coin_reward': d['coins'],
            'claimed_at': None, 'claimable': False,
        }
    current = row.get('current_count', 0) or 0
    target = row.get('target_count', d['target']) or d['target']
    claimed = row.get('claimed_at') is not None
    return {
        'branch_key':  key,
        'current':     current,
        'target':      target,
        'xp_reward':   row.get('xp_reward', d['xp']),
        'coin_reward': row.get('coin_reward', d['coins']),
        'claimed_at':  row.get('claimed_at'),
        'claimable':   (not claimed) and current >= target,
    }


@app.route('/api/map/milestones', methods=['GET'])
@require_auth
def map_milestones():
    """Milestone definitions + claim status + branch progress for current user."""
    try:
        emp_res = db.table('employees') \
            .select('total_xp, level, syb_coins, total_deals, full_name, title') \
            .eq('id', request.user_id).single().execute()
        emp_data = emp_res.data or {}
        total_xp = emp_data.get('total_xp', 0) or 0

        claims_res = db.table('milestone_claims') \
            .select('milestone_idx, xp_awarded, coins_awarded, claimed_at') \
            .eq('employee_id', request.user_id).execute()
        claimed_by_idx = {c['milestone_idx']: c for c in (claims_res.data or [])}

        milestones_out = []
        for m in MAP_MILESTONES:
            unlocked = total_xp >= m['xp_req']
            claimed = m['idx'] in claimed_by_idx
            milestones_out.append({
                **m,
                'unlocked':   unlocked,
                'claimed':    claimed,
                'claimable':  unlocked and not claimed and (m['reward_xp'] > 0 or m['reward_coins'] > 0),
                'claimed_at': claimed_by_idx.get(m['idx'], {}).get('claimed_at'),
            })

        branches_res = db.table('branch_progress') \
            .select('branch_key, current_count, target_count, xp_reward, coin_reward, claimed_at') \
            .eq('employee_id', request.user_id).execute()
        branches_by_key = {b['branch_key']: b for b in (branches_res.data or [])}
        branches_out = [_branch_view(k, branches_by_key.get(k)) for k in MAP_BRANCH_KEYS]

        return success_response({
            'employee':   emp_data,
            'milestones': milestones_out,
            'branches':   branches_out,
        })
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/map/claim/<int:idx>', methods=['POST'])
@rate_limit('map_claim', max_per_min=10)
def claim_map_milestone(idx):
    """Claim the reward for milestone <idx>. Server validates eligibility + uniqueness."""
    if idx < 0 or idx >= len(MAP_MILESTONES):
        return error_response('invalid milestone index', 400)
    m = MAP_MILESTONES[idx]
    if m['reward_xp'] <= 0 and m['reward_coins'] <= 0:
        return error_response('no reward for this milestone', 400)
    try:
        result = db.rpc('claim_milestone_reward', {
            'p_employee_id':   request.user_id,
            'p_milestone_idx': m['idx'],
            'p_milestone_key': m['key'],
            'p_required_xp':   m['xp_req'],
            'p_reward_xp':     m['reward_xp'],
            'p_reward_coins':  m['reward_coins'],
        }).execute()
        data = result.data or {}
        if isinstance(data, dict) and data.get('error'):
            return error_response(data.get('error'), 400)
        invalidate_user_cache(request.user_id)
        return success_response(data, 'تم استلام كافأة المحطة 🏆')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/map/branches/<branch_key>/claim', methods=['POST'])
@rate_limit('branch_claim', max_per_min=10)
def claim_map_branch(branch_key):
    """Claim the reward for a completed skill branch."""
    if branch_key not in MAP_BRANCH_KEYS:
        return error_response('invalid branch key', 400)
    try:
        result = db.rpc('claim_branch_reward', {
            'p_employee_id': request.user_id,
            'p_branch_key':  branch_key,
        }).execute()
        data = result.data or {}
        if isinstance(data, dict) and data.get('error'):
            return error_response(data.get('error'), 400)
        invalidate_user_cache(request.user_id)
        return success_response(data, 'تم استلام كافأة الفرع 🎯')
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
        with contextlib.suppress(Exception):
            db.rpc('award_xp_and_coins', {
                'p_employee_id': user_id,
                'p_xp': xp,
                'p_coins': coins,
                'p_reason': 'تسجيل حضور',
                'p_ref_type': 'action',
            }).execute()

        # سجل الأكشن
        with contextlib.suppress(Exception):
            db.table('actions_log').insert({
                'employee_id': user_id,
                'action': 'check_in',
                'xp_earned': xp,
                'coins_earned': coins,
                'details': {'date': today}
            }).execute()

        with contextlib.suppress(Exception):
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
            with contextlib.suppress(Exception):
                emp_row = db.table('employees').select('full_name').eq('id', user_id).limit(1).execute()
                if emp_row.data:
                    emp_name = emp_row.data[0].get('full_name')
            reason = {
                'outside_office': 'سجّل حضور وهو خارج نطاق المكتب',
                'no_gps': 'سجّل حضور بدون تفعيل تحديد الموقع',
                'gps_weak': 'سجّل حضور وإشارة الموقع ضعيفة/غير موثوقة',
            }.get(location_status, 'حضور بموقع غير مؤكَّد')
            with contextlib.suppress(Exception):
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
            with contextlib.suppress(Exception):
                db.rpc('award_xp_and_coins', {
                    'p_employee_id': user_id,
                    'p_xp': bonus_xp,
                    'p_coins': bonus_coins,
                    'p_reason': f'يوم عمل كامل ({hours_worked:.1f} ساعة)',
                    'p_ref_type': 'action',
                }).execute()

        with contextlib.suppress(Exception):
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
                with contextlib.suppress(Exception):
                    t = datetime.fromisoformat(r['check_in'].replace('Z', ''))
                    e['avg_checkin'].append(t.hour * 60 + t.minute)
            if r.get('check_out'):
                e['days_checked_out'] += 1
                with contextlib.suppress(Exception):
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
    try:
        with open('/root/gamified-crm/.internal_token') as _f:
            _secret = _f.read().strip()
    except Exception:
        _secret = ''
    if not _secret or request.headers.get('X-Internal-Token', '') != _secret:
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
            with contextlib.suppress(Exception):
                db.table('activity_feed').insert({
                    'employee_id': eid,
                    'event_type': 'checkout_reminder',
                    'title': '⏰ متنساش تسجّل انصرافك',
                    'message': 'سجّلت حضور النهاردة ولسه ماسجّلتش انصراف، افتح التطبيق وسجّل انصرافك.',
                    'icon': '⏰',
                    'is_public': False,
                    'metadata': {'kind': 'checkout_reminder', 'date': today},
                }).execute()
            with contextlib.suppress(Exception):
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
        days = int(request.args.get('days', 7))
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()

        # جمع إحصائيات الأسبوع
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
    except Exception:
        return success_response({
            'stats': {'period_days': 7, 'total_actions': 0, 'action_breakdown': {}, 'top_performers': [], 'total_xp_awarded': 0},
            'ai_report': '',
            'generated_at': datetime.utcnow().isoformat(),
        })


# ==================== AD CAMPAIGNS (الإعلانات) ====================

@app.route('/api/admin/ads', methods=['GET'])
@check_role(['admin', 'manager', 'sales_agent'])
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
            q = q.or_(f"name.ilike.%{search}%,platform_campaign_id.ilike.%{search}%,notes.ilike.%{search}%")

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
@check_role(['admin', 'manager', 'sales_agent'])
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
@check_role(['admin', 'manager'])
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
@check_role(['admin', 'manager', 'sales_agent'])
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
@check_role(['admin', 'manager'])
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
@check_role(['admin', 'manager'])
@audit_log('ad_campaigns_bulk_delete')
def delete_multiple_ad_campaigns():
    """حذف جماعي للإعلانات."""
    try:
        body = request.get_json() or {}
        ad_ids = body.get('ids', [])
        if not ad_ids:
            return error_response('يجب تحديد معرّفات للحذف', 400)

        # فك ارتباط الليدز قبل الحذف
        with contextlib.suppress(Exception):
            db.table('leads').update(
                {'ad_campaign_id': None}
            ).in_('ad_campaign_id', ad_ids).execute()

        db.table('ad_campaigns').delete().in_('id', ad_ids).execute()
        return success_response(None, f'تم حذف {len(ad_ids)} من الإعلانات بنجاح')
    except Exception as e:
        return error_response(f"Ads Bulk Delete Error: {str(e)}", 500)


@app.route('/api/admin/ads/dashboard', methods=['GET'])
@check_role(['admin', 'manager'])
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
@check_role(['admin', 'manager'])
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
    """Round-robin assign a webhook lead to the next available agent."""
    try:
        agents = db.table('employees').select('id').eq(
            'role', 'agent'
        ).eq('is_active', True).order('last_lead_assigned_at', desc=False).limit(1).execute()
        if agents.data:
            agent_id = agents.data[0]['id']
            db.table('leads').update({
                'assigned_to': agent_id,
                'status': 'new',
            }).eq('id', lead_id).execute()
            db.table('employees').update({
                'last_lead_assigned_at': datetime.utcnow().isoformat(),
            }).eq('id', agent_id).execute()
    except Exception:
        pass  # auto-assign failure shouldn't block lead creation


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
    try:
        # التحقق من التوقيع (اختياري لو FB_APP_SECRET موجود)
        if FB_APP_SECRET:
            sig_header = request.headers.get('X-Hub-Signature-256', '')
            expected = 'sha256=' + hmac.new(
                FB_APP_SECRET.encode(), request.data, hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(sig_header, expected):
                return jsonify({'error': 'Invalid signature'}), 403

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

                # حاول تجيب بيانات الليد من Graph API
                lead_data = _fetch_facebook_lead(leadgen_id) if leadgen_id else {}

                phone = lead_data.get('phone', '')
                name = lead_data.get('name')
                email = lead_data.get('email')

                if not phone:
                    continue

                phone_clean = re.sub(r'\D', '', phone)

                row = {
                    'phone': phone,
                    'phone_clean': phone_clean,
                    'name': name,
                    'email': email,
                    'source': 'facebook_lead_ad',
                    'status': 'new',
                    'quality': 'warm',
                    'imported_from': f'fb_leadgen_{leadgen_id}',
                }

                if campaign:
                    row['ad_campaign_id'] = campaign['id']
                    row['utm_source'] = campaign.get('utm_source') or 'facebook'
                    row['utm_medium'] = campaign.get('utm_medium') or 'paid'
                    row['utm_campaign'] = campaign.get('utm_campaign') or campaign.get('name')
                    if campaign.get('project_id'):
                        row['project_id'] = campaign['project_id']

                result = db.table('leads').insert(row).execute()
                if result.data:
                    leads_created += 1
                    lead_id = result.data[0]['id']

                    # تحديث عداد الويب هوك
                    if campaign:
                        db.table('ad_campaigns').update({
                            'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + 1,
                            'updated_at': datetime.utcnow().isoformat(),
                        }).eq('id', campaign['id']).execute()

                    # توزيع تلقائي
                    if campaign and campaign.get('auto_assign'):
                        _auto_assign_lead(lead_id)

                    # webhook outbound
                    fire_webhooks('lead.created', result.data[0])

        return jsonify({'status': 'ok', 'leads_created': leads_created}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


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
        return {}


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
            if item.get('project_id'):
                row['project_id'] = item['project_id']
            elif campaign.get('project_id'):
                row['project_id'] = campaign['project_id']

            result = db.table('leads').insert(row).execute()
            if result.data:
                created.append(result.data[0])

                if campaign.get('auto_assign'):
                    _auto_assign_lead(result.data[0]['id'])

                fire_webhooks('lead.created', result.data[0])

        # تحديث عداد الويب هوك
        if created:
            db.table('ad_campaigns').update({
                'webhook_leads_count': (campaign.get('webhook_leads_count') or 0) + len(created),
                'updated_at': datetime.utcnow().isoformat(),
            }).eq('id', campaign['id']).execute()

        return jsonify({
            'status': 'ok',
            'leads_created': len(created),
            'leads': [{'id': ld['id'], 'phone': ld['phone']} for ld in created],
        }), 201 if created else 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/ads/<ad_id>/webhook', methods=['POST'])
@check_role(['admin', 'manager'])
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
@check_role(['admin', 'manager'])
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
@check_role(['admin', 'manager'])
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


# ==================== WHATSAPP via QR (Baileys gateway) ====================
# Multi-account WhatsApp linked by QR. A separate Node gateway holds the live
# sockets; these endpoints manage accounts and bridge messages in/out.

def _verify_gateway_secret() -> bool:
    secret = os.getenv('WA_GATEWAY_SECRET', '')
    return bool(secret) and request.headers.get('X-Gateway-Secret') == secret


def _wa_upsert_chat(account_id, chat_jid, name=None, phone=None, is_group=False):
    """Find or create a wa_chats row; returns its id (or None)."""
    try:
        existing = db.table('wa_chats').select('id').eq(
            'account_id', account_id
        ).eq('chat_jid', chat_jid).limit(1).execute()
        if existing.data:
            chat_id = existing.data[0]['id']
            db.table('wa_chats').update({
                'name': name, 'phone': phone,
                'last_message_at': datetime.utcnow().isoformat(),
            }).eq('id', chat_id).execute()
            return chat_id
        created = db.table('wa_chats').insert({
            'account_id': account_id, 'chat_jid': chat_jid, 'name': name,
            'phone': phone, 'is_group': is_group,
            'last_message_at': datetime.utcnow().isoformat(),
        }).execute()
        return (created.data or [{}])[0].get('id')
    except Exception as e:
        logger.error('wa_upsert_chat failed: %s', e)
        return None


def _wa_ensure_lead(phone, name=None):
    """Create a lead for a WhatsApp number if it doesn't exist (dedupe by phone)."""
    if not phone:
        return None
    try:
        clean = phone.lstrip('+').replace(' ', '')
        existing = db.table('leads').select('id').eq('phone_clean', clean).limit(1).execute()
        if existing.data:
            return existing.data[0]['id']
        created = db.table('leads').insert({
            'name': name or 'عميل واتساب', 'phone': phone, 'phone_clean': clean,
            'source': 'whatsapp_qr', 'status': 'new', 'quality': 'cold',
        }).execute()
        return (created.data or [{}])[0].get('id')
    except Exception:
        return None


def _wa_analyze_chats(account_id, chats):
    """Run AI analysis over a batch of chats and store summary/score on wa_chats."""
    for ch in chats or []:
        try:
            res = ai_client.analyze_chat(ch.get('name'), ch.get('phone'), ch.get('messages') or [])
            db.table('wa_chats').update({
                'ai_summary': res.get('summary'), 'ai_score': res.get('score'),
                'ai_status': res.get('status'),
            }).eq('account_id', account_id).eq('chat_jid', ch.get('jid')).execute()
        except Exception:
            continue


# ---- Admin: account management ----

@app.route('/api/wa/accounts', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_create', 'wa_account')
def wa_create_account():
    """إنشاء حساب واتساب جديد وبدء الربط (يطلّع QR)."""
    data = request.json or {}
    label = (data.get('label') or '').strip()
    if not label:
        return error_response('اسم الحساب مطلوب', 400)
    try:
        row = db.table('wa_accounts').insert({
            'label': label, 'team_id': data.get('team_id'),
            'status': 'connecting', 'provider': data.get('provider', 'baileys'),
            'created_by': request.user_id,
        }).execute()
        acc = (row.data or [{}])[0]
        wa_gateway.start_session(acc.get('id'))  # graceful if gateway down
        return success_response(acc, 'تم إنشاء الحساب — امسح الـ QR للربط')
    except Exception as e:
        return error_response(str(e), 500)


@app.route('/api/wa/accounts', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_list_accounts():
    """كل حسابات الواتساب + حالتها."""
    try:
        rows = db.table('wa_accounts').select(
            'id, label, phone, status, provider, team_id, last_seen, created_at'
        ).order('created_at', desc=True).execute()
        return success_response({'accounts': rows.data or []})
    except Exception:
        return success_response({'accounts': []})


@app.route('/api/wa/accounts/<account_id>/qr', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_account_qr(account_id):
    """يجيب الـ QR الحالي للحساب من الـ gateway."""
    return success_response(wa_gateway.get_qr(account_id))


@app.route('/api/wa/accounts/<account_id>/logout', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_logout', 'wa_account')
def wa_account_logout(account_id):
    wa_gateway.logout(account_id)
    with contextlib.suppress(Exception):
        db.table('wa_accounts').update({'status': 'disconnected'}).eq('id', account_id).execute()
    return success_response({}, 'تم فصل الحساب')


@app.route('/api/wa/accounts/<account_id>/reconnect', methods=['POST'])
@check_role(['admin'])
@audit_log('wa_account_reconnect', 'wa_account')
def wa_account_reconnect(account_id):
    """إعادة الاتصال بحساب مفصول — يبدأ جلسة جديدة فيطلّع QR للمسح."""
    wa_gateway.start_session(account_id)  # graceful لو الـ gateway مش متاح
    with contextlib.suppress(Exception):
        db.table('wa_accounts').update({'status': 'connecting'}).eq('id', account_id).execute()
    return success_response({}, 'جاري إعادة الاتصال — امسح الـ QR')


@app.route('/api/wa/accounts/<account_id>', methods=['DELETE'])
@check_role(['admin'])
@audit_log('wa_account_delete', 'wa_account')
def wa_account_delete(account_id):
    wa_gateway.logout(account_id)
    with contextlib.suppress(Exception):
        db.table('wa_accounts').delete().eq('id', account_id).execute()
    return success_response({}, 'تم حذف الحساب')


@app.route('/api/wa/accounts/<account_id>/chats', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_account_chats(account_id):
    """محادثات حساب معيّن."""
    try:
        rows = db.table('wa_chats').select('*').eq(
            'account_id', account_id
        ).order('last_message_at', desc=True).limit(500).execute()
        return success_response({'chats': rows.data or []})
    except Exception:
        return success_response({'chats': []})


@app.route('/api/wa/chats/<chat_id>/messages', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_chat_messages(chat_id):
    try:
        rows = db.table('wa_messages').select('*').eq(
            'chat_id', chat_id
        ).order('ts', desc=False).limit(300).execute()
        return success_response({'messages': rows.data or []})
    except Exception:
        return success_response({'messages': []})


@app.route('/api/wa/conversations', methods=['GET'])
@check_role(['admin', 'manager'])
def wa_all_conversations():
    """كل المحادثات عبر كل الحسابات."""
    try:
        rows = db.table('wa_chats').select(
            '*, wa_accounts(label)'
        ).order('last_message_at', desc=True).limit(500).execute()
        return success_response({'conversations': rows.data or []})
    except Exception:
        return success_response({'conversations': []})


@app.route('/api/wa/send', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
def wa_send_message():
    """إرسال رسالة يدوية من موظف عبر حساب مربوط."""
    data = request.json or {}
    account_id = data.get('account_id')
    to = data.get('to')
    text = (data.get('text') or '').strip()
    if not account_id or not to or not text:
        return error_response('account_id و to و text مطلوبين', 400)
    res = wa_gateway.send_message(account_id, to, text)
    with contextlib.suppress(Exception):
        chat_id = _wa_upsert_chat(account_id, to, phone=to)
        db.table('wa_messages').insert({
            'account_id': account_id, 'chat_id': chat_id, 'direction': 'outbound',
            'body': text, 'type': 'text',
        }).execute()
    return success_response(res)


# ---- Internal: called by the Node gateway (secret-protected) ----

@app.route('/api/wa/gateway/status', methods=['POST'])
def wa_gateway_status():
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    acc_id = data.get('account_id')
    if not acc_id:
        return error_response('account_id required', 400)
    # تجاهل أي account_id مش UUID صالح (زي testqr) عشان مايضربش الداتابيز بـ 400
    import uuid as _uuid
    try:
        _uuid.UUID(str(acc_id))
    except (ValueError, AttributeError, TypeError):
        return success_response({'skipped': True})
    upd = {'status': data.get('status', 'connecting')}
    if data.get('phone'):
        upd['phone'] = data['phone']
    if data.get('status') == 'connected':
        upd['last_seen'] = datetime.utcnow().isoformat()
    with contextlib.suppress(Exception):
        db.table('wa_accounts').update(upd).eq('id', acc_id).execute()
    return success_response({})


@app.route('/api/wa/gateway/inbound', methods=['POST'])
def wa_gateway_inbound():
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    acc_id = data.get('account_id')
    chat_jid = data.get('chat_jid')
    from_phone = (data.get('from') or '').lstrip('+')
    body = data.get('body') or ''
    if not acc_id or not chat_jid:
        return error_response('account_id and chat_jid required', 400)

    # 🛡️ Idempotency: البوابة ممكن تسلّم نفس الرسالة أكتر من مرة (retry/reconnect)
    # فلو الـ wa_msg_id ده اتعالج قبل كده، نتجاهله عشان مايتبعتش رد مكرر.
    _wmid = data.get('wa_msg_id')
    if _wmid:
        with contextlib.suppress(Exception):
            _seen = db.table('wa_messages').select('id').eq(
                'wa_msg_id', _wmid).eq('direction', 'inbound').limit(1).execute()
            if _seen.data:
                return success_response({'duplicate': True})

    chat_id = _wa_upsert_chat(acc_id, chat_jid, data.get('name'), from_phone,
                              bool(data.get('is_group')))
    with contextlib.suppress(Exception):
        db.table('wa_messages').insert({
            'account_id': acc_id, 'chat_id': chat_id, 'direction': 'inbound',
            'body': body, 'type': data.get('type', 'text'),
            'media_url': data.get('media_url'), 'wa_msg_id': data.get('wa_msg_id'),
        }).execute()

    # ── استلام الموظف: "خلاص بقى معايا" → نوقف التذكير ونبعتله العميل اللي بعده ──
    if not data.get('is_group') and from_phone:
        with contextlib.suppress(Exception):
            import escalation
            ack = escalation.acknowledge(supabase, from_phone, body)
            if ack.get('acked', 0) > 0:
                wa_gateway.send_message(acc_id, chat_jid,
                                        'تمام يا فندم، وقفنا التذكير ✅ شكراً على المتابعة.')
                # ابعت العميل اللي بعده فوراً لو فيه
                escalation.send_next_pending(supabase, ack.get('employee_id'), wa_gateway.send_message)
                return success_response({'chat_id': chat_id, 'employee_ack': True})

    # route to the bots (skip groups)
    replied = False
    if not data.get('is_group') and from_phone:
        try:
            from bot_agents import handle_incoming_message
            media = None
            if data.get('media_id') and data.get('type') in ('image', 'document', 'audio'):
                media = {
                    'media_id': data.get('media_id'),
                    'type': data.get('type'),
                    'mime_type': data.get('mime_type'),
                    'media_url': data.get('media_url')
                }
            bot_result = handle_incoming_message(supabase, from_phone, body, media)
            reply = bot_result.get('reply')
            if reply:
                wa_gateway.send_message(acc_id, chat_jid, reply)
                replied = True
                with contextlib.suppress(Exception):
                    db.table('wa_messages').insert({
                        'account_id': acc_id, 'chat_id': chat_id, 'direction': 'outbound',
                        'body': reply, 'type': 'text',
                    }).execute()
            # ── لو حصل تحويل لموظف، نسجّله ونبعت للموظف على الواتساب ──
            notify = bot_result.get('notify') or {}
            if notify.get('type') in ('sales_handoff', 'hr_handoff'):
                _create_escalation_from_bot(acc_id, from_phone, chat_jid, bot_result)
            elif notify.get('type') == 'manager_escalation':
                with contextlib.suppress(Exception):
                    import escalation
                    _cust_name = None
                    _lr = db.table('leads').select('name').eq(
                        'phone_clean', from_phone).eq('is_active', True).limit(1).execute()
                    if _lr.data:
                        _cust_name = _lr.data[0].get('name')
                    escalation.notify_management(
                        supabase, wa_gateway.send_message, account_id=acc_id,
                        customer_phone=from_phone, customer_name=_cust_name,
                        complaint_text=notify.get('complaint', ''))
        except Exception as e:
            logger.error('wa inbound bot routing failed: %s', e)

    return success_response({'chat_id': chat_id, 'replied': replied})


def _create_escalation_from_bot(account_id, customer_phone, chat_jid, bot_result):
    """ينشئ تحويل ويبعت أول إشعار للموظف على الواتساب (مع نصيحة الذكاء)."""
    try:
        import escalation
        notify = bot_result.get('notify') or {}
        employee_id = notify.get('employee_id') or bot_result.get('handoff_to')
        summary = notify.get('body') or ''
        customer_name, lead_id, score, ai_action = None, None, 50, 'follow_up'
        with contextlib.suppress(Exception):
            lead = db.table('leads').select('id, name, status').eq(
                'phone_clean', customer_phone).eq('is_active', True).limit(1).execute()
            if lead.data:
                lead_id = lead.data[0]['id']
                customer_name = lead.data[0].get('name')
                res = ai_client.analyze_lead(
                    {'phone': customer_phone, 'name': customer_name,
                     'status': lead.data[0].get('status', 'interested')}, [])
                score = res.get('lead_score', 50)
                ai_action = res.get('recommended_action')
        rec = escalation.recommend_action(score, ai_action)
        h = escalation.create_handoff(
            supabase, lead_id=lead_id, employee_id=employee_id,
            customer_phone=customer_phone, customer_name=customer_name, summary=summary,
            recommended_action=rec, ai_score=score, account_id=account_id, chat_jid=chat_jid)
        if h:
            escalation.send_first_notification(supabase, h, wa_gateway.send_message)
    except Exception as e:
        logger.error('escalation creation failed: %s', e)


@app.route('/api/wa/gateway/history', methods=['POST'])
def wa_gateway_history():
    """يستقبل قائمة الشاتات عند ربط الحساب → يخزّن + ينشئ leads + يحلّل."""
    if not _verify_gateway_secret():
        return error_response('unauthorized', 401)
    data = request.json or {}
    acc_id = data.get('account_id')
    chats = data.get('chats') or []
    if not acc_id:
        return error_response('account_id required', 400)
    stored = 0
    for ch in chats:
        cid = _wa_upsert_chat(acc_id, ch.get('jid'), ch.get('name'),
                              ch.get('phone'), bool(ch.get('is_group')))
        if cid:
            lead_id = _wa_ensure_lead(ch.get('phone'), ch.get('name'))
            if lead_id:
                with contextlib.suppress(Exception):
                    db.table('wa_chats').update({'lead_id': lead_id}).eq('id', cid).execute()
            stored += 1
    # analyze (inline — heuristic fallback is instant; real AI batched by gateway)
    _wa_analyze_chats(acc_id, chats)
    return success_response({'stored': stored, 'total': len(chats)})


# ==================== SMS NOTIFICATIONS ====================

@app.route('/api/notifications/sms', methods=['POST'])
@check_role(['admin', 'manager', 'sales_agent'])
@rate_limit('sms_send', max_per_min=20)
def send_sms_notification():
    """إرسال SMS لرقم (للأرقام اللي مش على واتساب). يفشل بأمان لو مفيش إعدادات."""
    data = request.json or {}
    to = (data.get('to') or '').strip()
    body = (data.get('body') or '').strip()
    if not to or not body:
        return error_response('to و body مطلوبين', 400)
    res = sms_client.send_sms(to, body)
    if res.get('skipped'):
        return error_response('SMS غير مفعّل — ظبّط مفاتيح Twilio', 503)
    if not res.get('ok'):
        return error_response(f"فشل الإرسال: {res.get('error')}", 502)
    return success_response(res, 'تم إرسال الرسالة')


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
    with contextlib.suppress(Exception):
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
    html = f"""<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">
<title>فاتورة {inv.get('invoice_no','')}</title>
<style>body{{font-family:'IBM Plex Sans Arabic',Arial;padding:32px;color:#1a1a1a}}
h1{{color:#D4A847}}table{{width:100%;border-collapse:collapse;margin:16px 0}}
td,th{{border:1px solid #ddd;padding:8px;text-align:right}}th{{background:#faf6ec}}
.tot{{text-align:left;font-size:18px;font-weight:bold}}</style></head><body>
<h1>AL SAEB — فاتورة</h1>
<p>رقم: <b>{inv.get('invoice_no','')}</b> · التاريخ: {(inv.get('created_at') or '')[:10]}</p>
<p>العميل: <b>{inv.get('client_name','')}</b> {('· ' + inv['client_email']) if inv.get('client_email') else ''}</p>
<table><thead><tr><th>البند</th><th>الكمية</th><th>السعر</th><th>الإجمالي</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class="tot">المجموع: {inv.get('subtotal',0)} {cur} · الضريبة: {inv.get('tax',0)} {cur}</p>
<p class="tot">الإجمالي: {inv.get('total',0)} {cur}</p>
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
    return success_response({
        'cleaned': cleaned, 'message_days': msg_days, 'log_days': log_days,
    }, message='تم التنظيف')


# ==================== RUN ====================


# ==================== FILE SERVING (production + dev) ====================
import os as _os
_storage_path = _os.path.abspath(_os.getenv('FILE_STORAGE_PATH', 'uploads'))
_files_url = _os.getenv('FILE_STORAGE_URL', '/files').rstrip('/')

@app.route(_files_url + '/<path:relpath>')
def serve_uploaded_file(relpath):
    return send_from_directory(_storage_path, relpath)

if __name__ == '__main__':
    # In dev, serve uploaded files via Flask (production: served by Nginx).
    import os as _os

    from flask import send_from_directory as _sfd
    _storage_path = _os.path.abspath(_os.getenv('FILE_STORAGE_PATH', 'uploads'))
    _files_url = _os.getenv('FILE_STORAGE_URL', '/files').rstrip('/')

    @app.route(_files_url + '/<path:relpath>')
    def _serve_uploaded_file(relpath):
        return _sfd(_storage_path, relpath)

    _port = int(_os.getenv('PORT', '5000'))
    _debug = _os.getenv('FLASK_DEBUG', '0') in ('1', 'true', 'True')
    app.run(host='0.0.0.0', port=_port, debug=_debug)
# end of app.py


@app.route('/api/_clientlog', methods=['POST'])
def _client_error_log():
    """تسجيل أخطاء الواجهة. محدود بمعدّل بالـ IP + حجم ملف أقصى عشان محدش يملّي القرص."""
    if not _ip_rate_ok('clientlog', max_per_min=20):
        return ('', 429)
    try:
        import time as _t
        body = request.get_data(as_text=True) or ''
        path = '/var/log/alsaeb-clienterr.log'
        # لو الملف كبر عن 20 ميجا نفضّيه (log rotation بسيط)
        with contextlib.suppress(Exception):
            if os.path.exists(path) and os.path.getsize(path) > 20 * 1024 * 1024:
                os.replace(path, path + '.1')
        with open(path, 'a') as _f:
            _f.write(_t.strftime('%Y-%m-%d %H:%M:%S') + ' | ' + body[:2000] + '\n')
    except Exception:
        pass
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
        if role not in ('admin', 'manager') and cur.data.get('assigned_to') != request.user_id:
            return error_response('مش مسموح — الليد ده مش مسند ليك', 403)
        tgt = db.table('employees').select('id, full_name').eq('id', to_agent).single().execute()
        if not tgt.data:
            return error_response('الموظف المستلم غير موجود', 404)
        db.table('leads').update({'assigned_to': to_agent}).eq('id', lead_id).execute()
        with contextlib.suppress(Exception):
            _me = db.table('employees').select('full_name').eq('id', request.user_id).single().execute()
            _frm = (_me.data or {}).get('full_name') or 'موظف'
            db.table('actions_log').insert({
                'employee_id': request.user_id, 'lead_id': lead_id, 'action': 'lead_transferred',
                'xp_earned': 0, 'coins_earned': 0,
                'details': {'to': tgt.data.get('full_name'), 'to_id': to_agent,
                            'summary': '↪️ {} حوّل الليد لـ {}'.format(_frm, tgt.data.get('full_name'))},
                'ref_type': 'lead_transfer',
            }).execute()
        with contextlib.suppress(Exception):
            notify_lead_assigned(to_agent, cur.data.get('name'), cur.data.get('phone'), lead_id)
        return success_response({'lead_id': lead_id, 'assigned_to': to_agent}, 'تم تحويل الليد ✅')
    except Exception as e:
        return error_response('خطأ في التحويل: ' + str(e), 500)


# ---- إشعارات: أي أكشن يعمله موظف (مش أدمن) يوصل لكل الأدمنز ----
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

_act_role_cache = {}

def _notify_actor(uid):
    now = _time_notify.time()
    e = _act_role_cache.get(uid)
    if e and e[1] > now:
        return e[0]
    try:
        r = db.table('employees').select('role, full_name').eq('id', uid).single().execute()
        role = (r.data or {}).get('role')
        nm = (r.data or {}).get('full_name') or 'موظف'
    except Exception:
        role, nm = None, 'موظف'
    _act_role_cache[uid] = ((role, nm), now + 120)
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
        with contextlib.suppress(Exception):
            db.table('activity_feed').insert(rows).execute()
        now = _time_notify.time()
        for a in admins:
            if now - _admin_push_throttle.get(a, 0) >= _ADMIN_PUSH_MIN_GAP:
                _admin_push_throttle[a] = now
                with contextlib.suppress(Exception):
                    send_push_to_employee(a, '🔔 نشاط موظف', msg, '/admin')
    except Exception:
        pass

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
        if role == 'admin':
            return response
        _th_notify.Thread(target=_notify_admins_action, args=(uid, actor, request.method, path), daemon=True).start()
    except Exception:
        pass
    return response

