"""
db_client.py — Dual-database layer for AlSaeb CRM.

Architecture:
  - Supabase Cloud  → Auth only (JWT verification, user management)
  - Local PostgREST → ALL CRM data (tables + RPCs)

The `db` object exposes `.table()` and `.rpc()` with the exact same API
as the Supabase Python client (both use postgrest-py under the hood),
so the change in app.py is a mechanical find-and-replace.

Usage in app.py:
  from db_client import db, supabase_auth
  # Data queries:       db.table('leads').select('*').eq('id', x).execute()
  # RPC calls:          db.rpc('award_xp_and_coins', {...}).execute()
  # Auth verification:  supabase_auth.auth.get_user(token)
"""

import logging
import os
import threading
import time

import jwt
from dotenv import load_dotenv

# Ensure env vars are loaded before initializing module-level variables
load_dotenv()

log = logging.getLogger(__name__)

# ─── Supabase (Auth only) ───────────────────────────────────────────
# We keep the Supabase client solely for auth operations:
#   supabase_auth.auth.get_user(token)
#   supabase_auth.auth.admin.update_user_by_id(...)
#   supabase_auth.auth.admin.create_user(...)

_SUPABASE_URL = os.getenv('SUPABASE_URL', '')
_SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_KEY', '')

supabase_auth = None  # initialized lazily or by init_clients()

# ─── Local PostgREST (all data) ─────────────────────────────────────
_LOCAL_POSTGREST_URL = os.getenv('LOCAL_POSTGREST_URL', 'http://localhost:3000')

# سر توقيع الـJWT اللي بيروح لـPostgREST. نفس القيمة اللي في
# PGRST_JWT_SECRET بتاعة الكونتينر — لو الاتنين اختلفوا، PostgREST
# بيرفض كل طلب بـ401. لو السر مش موجود، `set_org` بتسكت والنظام
# بيشتغل زي الأول من غير سياق شركة (الوضع الحالي قبل تفعيل RLS).
_JWT_SECRET = os.getenv('POSTGREST_JWT_SECRET', '').strip()

# الدور اللي الطلب بيتنفّذ بيه في القاعدة. لازم يطابق
# PGRST_DB_ANON_ROLE في docker-compose.yml.
_PGRST_ROLE = os.getenv('POSTGREST_DB_ROLE', 'alsaeb_api').strip()

# ⚠️ الشركة الافتراضية لسيرفر بشركة **واحدة** (تفعيل RLS، ٥ أكتوبر ٢٠٢٦).
#
# مع RLS، طلب لـPostgREST من غير توكن شركة = صفر صفوف. الطلبات الموثّقة بتاخد
# شركتها، بس الكرون والويبهوك وبوابة الواتساب والخيوط الخلفية مالهمش مستخدم —
# كانوا هيشتغلوا على قاعدة «فاضية» في صمت. DEFAULT_ORG_ID بيدّي أي خيط مالوش
# شركة صريحة توكن الشركة الوحيدة.
#
# ⛔ أمان سيرفر فيه أكتر من شركة مش معتمد على ده: `core.tenant_mode_is_unsafe()`
# بيرفض أي طلب لو ظهرت شركة تانية والعزل التطبيقي (MULTI_TENANT) مقفول.
_DEFAULT_ORG = '' if os.getenv('BARQ_STRICT_ORG') == '1' else os.getenv('DEFAULT_ORG_ID', '').strip()
_TOKEN_TTL = 60

db = None  # initialized lazily or by init_clients()


class _LocalDB:
    """
    غلاف رفيع حوالين SyncPostgrestClient بنفس واجهة supabase.table()/rpc().

    ⚠️ العميل **لكل خيط (thread)** مش واحد مشترك.

    السبب أمني مش أدائي. عزل المستأجرين في القاعدة (RLS) محتاج إن كل
    طلب يوصل ومعاه شركته، والطريقة الوحيدة لده في PostgREST هي هيدر
    Authorization لكل طلب. و`SyncPostgrestClient.auth()` بيغيّر الهيدر
    على **العميل نفسه** — يعني لو العميل مشترك بين الخيوط، الطلب اللي
    بيتنفّذ في نفس اللحظة على خيط تاني بياخد توكن الشركة الغلط.

    جونيكورن هنا شغّال ٤ عمّال × ٨ خيوط = ٣٢ خيط متوازي. عميل مشترك
    مع `auth()` لكل طلب = تسريب بيانات بين الشركات تحت الحِمل، وهو
    **بالظبط** النوع اللي مابيظهرش في الاختبارات ولا في التطوير.

    عميل لكل خيط بيحل ده من أصله: التوكن بيتحط على الخيط اللي بيخدم
    الطلب، ومحدش تاني بيشوفه. التكلفة ٣٢ اتصال pool بدل واحد.
    """

    def __init__(self, base_url: str):
        self._base_url = base_url
        self._local = threading.local()

    @property
    def _client(self):
        c = getattr(self._local, 'client', None)
        if c is None:
            from local_postgrest import LocalPostgrestClient
            c = LocalPostgrestClient(base_url=self._base_url)
            self._local.client = c
        return c

    def set_org(self, org_id):
        """
        بيربط الطلبات الجاية على **الخيط ده** بالشركة دي.

        بيوقّع JWT قصير العمر بـPOSTGREST_JWT_SECRET وفيه claim اسمه
        `organization_id` — وده اللي `app.current_org()` في القاعدة
        بيقراه (شوف migrations/2026_08_13_rls_tenant_isolation.sql).

        `org_id=None` بيشيل التوكن — الطلب بيرجع للدور المجهول
        (`alsaeb_api`) من غير سياق شركة. مع RLS مفعّل ده معناه
        **صفر صفوف**، وده المطلوب: مفيش سياق = مفيش وصول.
        """
        if not _JWT_SECRET:
            return                      # مفيش سر → مفيش توكن، الوضع القديم
        self._local.org = org_id
        self._local.tok_exp = 0         # التوكن بيتعمل وقت الاستعلام (_fresh)
        org_id = org_id or _DEFAULT_ORG
        if not org_id:
            # ⚠️ مش `auth(None)` — دي بترمي ValueError في postgrest 0.19
            # ("Neither bearer token or basic authentication scheme is
            # provided"). شيل الهيدر مباشرةً هو الطريقة الوحيدة للمسح.
            self._client.session.headers.pop('Authorization', None)
            return
        self._sign(org_id)

    def _sign(self, org_id):
        token = jwt.encode(
            {
                'organization_id': str(org_id),
                # الدور لازم يبقى صريح: من غيره PostgREST بيرجع للدور
                # المجهول، وده شغّال دلوقتي بس بيبقى اعتماد على إعداد
                # في docker-compose بدل حاجة مكتوبة في الكود.
                'role': _PGRST_ROLE,
                'exp': int(time.time()) + _TOKEN_TTL,   # عمره دقيقة — بيتجدّد قبل ما يخلص
            },
            _JWT_SECRET,
            algorithm='HS256',
        )
        self._client.auth(token)
        self._local.tok_exp = time.time() + _TOKEN_TTL - 10

    def _fresh(self):
        """خيط طويل العمر (كرون/خلفية) كان توكنه هيخلص بعد دقيقة — بنجدّده قبل كل استعلام."""
        if not _JWT_SECRET:
            return
        org = getattr(self._local, 'org', None) or _DEFAULT_ORG
        if org and time.time() >= getattr(self._local, 'tok_exp', 0):
            self._sign(org)

    def table(self, name: str):
        """Returns a SyncRequestBuilder — same type as supabase.table()."""
        self._fresh()
        return self._client.from_(name)

    def rpc(self, fn_name: str, params: dict | None = None):
        """Returns a SyncFilterRequestBuilder — same type as supabase.rpc()."""
        self._fresh()
        return self._client.rpc(fn_name, params or {})


def init_clients():
    """Call once at app startup (after env vars are loaded)."""
    global db, supabase_auth

    supabase_url = os.getenv('SUPABASE_URL') or _SUPABASE_URL
    supabase_key = os.getenv('SUPABASE_SERVICE_KEY') or _SUPABASE_KEY
    local_postgrest_url = os.getenv('LOCAL_POSTGREST_URL') or _LOCAL_POSTGREST_URL

    # --- Supabase (auth) ---
    if supabase_url and supabase_key:
        try:
            from supabase import create_client
            supabase_auth = create_client(supabase_url, supabase_key)
            log.info('Supabase auth client initialized (%s)', supabase_url)
        except Exception as e:
            log.warning('Failed to init Supabase auth client: %s', e)
    else:
        log.warning('SUPABASE_URL / SUPABASE_SERVICE_KEY not set — auth will fail')

    # --- Local PostgREST (data) ---
    try:
        db = _LocalDB(local_postgrest_url)
        log.info('Local DB client initialized (%s)', local_postgrest_url)
    except Exception as e:
        log.error('Failed to init local DB client: %s', e)
        raise


# ─── Fallback mode ──────────────────────────────────────────────────
# If LOCAL_POSTGREST_URL is not set (dev without Docker), fall back to
# routing everything through Supabase (original behavior).

class _SupabaseFallback:
    """Wraps the Supabase client so db.table() / db.rpc() still work."""

    def __init__(self, client):
        self._client = client

    def set_org(self, org_id):
        """
        بلا عمل — وضع Supabase الاحتياطي مالوش سياق شركة على مستوى
        القاعدة. موجودة عشان اللي بينادي مايحتاجش يسأل هو في أنهي وضع.
        """

    def table(self, name: str):
        return self._client.table(name)

    def rpc(self, fn_name: str, params: dict | None = None):
        return self._client.rpc(fn_name, params or {})


def init_fallback_mode():
    """Use Supabase for EVERYTHING (original behavior). For dev without local PG."""
    global db, supabase_auth
    from supabase import create_client
    supabase_url = os.getenv('SUPABASE_URL') or _SUPABASE_URL
    supabase_key = os.getenv('SUPABASE_SERVICE_KEY') or _SUPABASE_KEY
    client = create_client(supabase_url, supabase_key)
    supabase_auth = client
    db = _SupabaseFallback(client)
    log.info('Running in FALLBACK mode — all data via Supabase (no local PG)')
