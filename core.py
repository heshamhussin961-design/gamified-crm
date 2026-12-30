"""
core.py — النواة المشتركة لـ AlSaeb CRM.

فيها الحاجات اللي كل الوحدات محتاجاها:
  • عملاء قاعدة البيانات (db / supabase) — عبر بروكسي يقرا من db_client وقت
    الاستدعاء مش وقت الاستيراد، عشان الاختبارات تقدر تستبدلهم.
  • مساعدات الرد: success_response / error_response
  • ديكوريتورز الصلاحيات: require_auth / check_role / audit_log / rate_limit
  • كاش التوثيق والأقفال

الملف ده **مابيستوردش app.py** — عشان مايحصلش استيراد دائري.
كل وحدة بتعمل: from core import db, success_response, require_auth, ...
"""

import base64
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import smtplib
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from functools import wraps

from flask import g, jsonify, request
from gotrue.errors import AuthApiError

import db_client
import firebase_client

logger = logging.getLogger('alsaeb')


# ═══════════════════════════════════════════════════════════════
#  quiet() — بديل contextlib.suppress اللي **بيتكلم**
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ المشكلة اللي اتصلّحت هنا:
# النظام كان فيه **١٥٢ موضع** بـ`contextlib.suppress(Exception)`.
# كلهم بيبلعوا العطل في صمت تام — مفيش سجل، مفيش تنبيه، مفيش أي أثر.
# ٨ أعطال حقيقية فضلت مستخبية شهور بسبب النمط ده: التصعيد ماشتغلش
# ولا مرة، وكرون بيفشل كل ساعة، ومفتاح اتسرّب في لوج.
#
# **الحل مش إننا نشيل الكتم.** فيه حالات الكتم فيها صح: فشل إشعار
# مايصحّش يمنع تسجيل ليد. الحل إن الكتم **يتسجّل** — الشغل يكمل،
# والعطل يبقى له أثر في اللوج.
#
#     مكتوم + مسجّل  ✅   (النظام يكمل، وإنت تعرف)
#     مكتوم + صامت   ❌   (النظام يكمل، ومحدش يعرف أبداً)
#
# الاستخدام — نفس الشكل بالظبط:
#     with quiet('إشعار الليد الجديد'):
#         send_push(...)

class quiet:
    """
    يكتم الاستثناء **ويسجّله**. بديل مباشر لـcontextlib.suppress.

    Args:
        what: وصف قصير للعملية — بيظهر في اللوج عشان تعرف إيه اللي فشل.
        level: 'warning' (افتراضي) أو 'debug' للحاجات المتوقّع فشلها.
    """

    __slots__ = ('what', 'level')

    def __init__(self, what='', level='warning'):
        self.what = what
        self.level = level

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            return False
        # KeyboardInterrupt و SystemExit مايتكتموش أبداً — دول
        # إشارات إيقاف مش أعطال، وكتمهم بيخلّي البرنامج مايردّش
        # على Ctrl+C ولا على إشارة الإيقاف من دوكر.
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            return False
        import traceback
        frame = traceback.extract_tb(tb)
        where = f'{frame[-1].filename.split("/")[-1]}:{frame[-1].lineno}' \
            if frame else '?'
        label = self.what or where
        getattr(logger, self.level, logger.warning)(
            'اتكتم عطل [%s] عند %s: %s: %s',
            label, where, exc_type.__name__, exc)
        return True


# ─────────────────────────────────────────────────────────────
# بروكسي قاعدة البيانات — بيوجّه وقت الاستدعاء مش وقت الاستيراد.
# ده مهم عشان الاختبارات بتستبدل db_client.db وقت التشغيل، ولو
# عملنا "from db_client import db" الربط هيتجمّد والاستبدال ما يشتغلش.
# ─────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════
#  عزل المستأجرين
# ═══════════════════════════════════════════════════════════════
#
#  المشكلة: ٥٣٥ استعلام في النظام. لو واحد بس نسي فلتر الشركة،
#  شركة تشوف ليدز شركة تانية — وده في العقارات معناه المنافس
#  شاف قائمة عملائك.
#
#  الحل مش إننا نراجع ٥٣٥ سطر ونتأكد إنهم صح. الحل إننا نحط
#  الفلتر في المكان الوحيد اللي كلهم بيعدّوا منه — البروكسي ده —
#  بحيث يبقى **مستحيل** تنسى، مش "حاول متنساش".
#
#  الوضع مطفي افتراضيًا (MULTI_TENANT=0) عشان النشر الحالي
#  ميتأثرش. يتفعّل بعد الهجرة.

# Pending profile. Enable only after enrollment and tenant provisioning.
BARQ_STRICT_ORG = os.getenv('BARQ_STRICT_ORG', '0') == '1'
BARQ_REQUIRE_MFA = os.getenv('BARQ_REQUIRE_MFA', '0') == '1'
MULTI_TENANT = os.getenv('MULTI_TENANT', '0').strip() in ('1', 'true', 'yes')

TENANT_COLUMN = 'organization_id'   # الاسم الموجود في schema_local.sql

# ⚠️ شركة افتراضية للسيرفر اللي فيه شركة **واحدة** (تفعيل RLS، ٥ أكتوبر ٢٠٢٦).
#
# مع MULTI_TENANT=1 أي استعلام من غير سياق شركة كان بيرمي TenantContextMissing —
# وده صح لما يبقى فيه أكتر من شركة. بس الكرون والويبهوك وبوابة الواتساب والخيوط
# الخلفية مابيعدّوش على require_auth، فعلى سيرفر بشركة واحدة كانوا هيقفوا كلهم في صمت
# (أخطر نقطة في WORK_REMAINING §١). DEFAULT_ORG_ID بيدّيهم سياق الشركة الوحيدة.
#
# ⛔ متحطوش على سيرفر فيه أكتر من شركة — ساعتها الطلب من غير سياق لازم يترفض.
# `tenant_default()` بيرفض يرجّعه لو القاعدة فيها أكتر من شركة.
DEFAULT_ORG_ID = (os.getenv('DEFAULT_ORG_ID') or '').strip()
_default_ok = None


def tenant_default():
    """الشركة الافتراضية لو آمنة (شركة واحدة بس في القاعدة)، وإلا None."""
    global _default_ok
    if BARQ_STRICT_ORG or not DEFAULT_ORG_ID:
        return None
    if _default_ok is None:
        try:
            # organizations جدول مشترك (من غير RLS) — العدّ بيشتغل من غير سياق
            n = len(db_client.db.table('organizations').select('id').limit(2).execute().data or [])
            _default_ok = n == 1
            if not _default_ok:
                logger.critical('DEFAULT_ORG_ID متظبط والقاعدة فيها %s شركة — اتجاهلناه', n)
        except Exception:
            logger.warning('مقدرناش نعدّ الشركات — الشركة الافتراضية متوقفة المرة دي', exc_info=True)
            return None
    return DEFAULT_ORG_ID if _default_ok else None

# ═══════════════════════════════════════════════════════════════
#  الحارس: مستحيل تشغّل أكتر من شركة والعزل مقفول
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ `MULTI_TENANT` بيقرا من متغير بيئة وافتراضيه `0`. يعني السطر
#  اللي فوق ده — لوحده — كان معناه إن **متغير بيئة واحد منسي في
#  `.env` بيطفّي طبقة العزل بالكامل**، والنظام يشتغل عادي من غير
#  أي علامة: مفيش خطأ، مفيش لوج، مجرد شركتين شايفين بيانات بعض.
#
#  ودي مش حالة نظرية — دي بالظبط اللي بيحصل أول ما ينزل عميل تاني
#  على سيرفر اتظبط أيام ما كان فيه عميل واحد.
#
#  الحل مش إننا نخلي الافتراضي `1` — ده هيكسر كل نشر حالي بشركة
#  واحدة (وكل الاختبارات) من غير داعي. الحل إننا **نسأل القاعدة**:
#  لو فيه أكتر من شركة والعزل مقفول، ارفض تشتغل.
#
#  الفحص بيجري مرة واحدة لكل عملية (worker) عند أول طلب موثّق —
#  مش عند الاستيراد، لأن القاعدة ساعتها لسه مش جاهزة.
#
#  الفشل مقفول **بس لما نتأكد**: لو الاستعلام نفسه فشل، بنسيب
#  الطلب يعدّي ونكتب تحذير. رفض كل الطلبات بسبب استعلام متعثّر
#  بيحوّل عطل مؤقت في القاعدة لتعطيل كامل للنظام.

_tenant_mode_checked = False
_tenant_mode_lock = threading.Lock()
_TENANT_MODE_MSG = (
    'العزل بين الشركات مقفول (MULTI_TENANT=0) والقاعدة فيها أكتر من '
    'شركة. النظام رفض يخدم الطلب عشان مايسربش بيانات شركة لشركة. '
    'ظبّط MULTI_TENANT=1 في .env وأعد التشغيل.'
)


# ─── الجيوكودينج (Nominatim) ───
# اتنقلت من `app.py` وقت التقسيم: بيستخدمها العقارات والملّاك.
def geocode_location(location_text, city='Dubai'):
    """Free geocoding via Nominatim (OpenStreetMap). Returns (lat, lng) or (None, None)."""
    if not location_text:
        return None, None
    try:
        q = f"{location_text}, {city}, UAE"
        url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(q)}&format=json&limit=1"
        req = urllib.request.Request(url, headers={'User-Agent': 'AlSaebCRM/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            if data:
                return float(data[0]['lat']), float(data[0]['lon'])
    except Exception:
        logger.debug('عطل مكتوم في core.geocode_location', exc_info=True)
    return None, None






def _is_admin_user():
    """هل المستخدم الحالي أدمن؟"""
    try:
        r = db.table('employees').select('role').eq('id', request.user_id).single().execute()
        return (r.data or {}).get('role') in ('admin', 'owner')
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (core._is_admin_user)', exc_info=True)
        return False


def _env_num(name: str, default, cast):
    """
    يقرأ رقم من البيئة بأمان — يتجاهل التعليقات/القيم الفاضية ولا يوقّع
    السيرفر لو القيمة غلط.

    اتنقلت من `app.py` وقت تقسيم الملف: بتتستخدم في ١٣ مكان وفي أكتر
    من وحدة، فمكانها الطبيعي هنا مش في الملف الكبير.
    """
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.split('#', 1)[0].strip()          # شيل أي تعليق inline
    if not raw or raw == '...':
        return default
    try:
        return cast(raw)
    except (TypeError, ValueError):
        logger.warning('قيمة %s غير صالحة (%r) — استخدمنا الافتراضي %s', name, raw, default)
        return default


def tenant_mode_is_unsafe():
    """
    True لو فيه أكتر من شركة في القاعدة والعزل مقفول.

    بترجّع False لو العزل مفعّل، أو لو مقدرناش نتأكد.
    """
    global _tenant_mode_checked
    if MULTI_TENANT:
        return False
    with _tenant_mode_lock:
        if _tenant_mode_checked:
            return _tenant_mode_checked == 'unsafe'
        state = 'ok'
        try:
            res = db_client.db.table('organizations').select('id').limit(2).execute()
            if len(res.data or []) > 1:
                state = 'unsafe'
                logger.critical('%s', _TENANT_MODE_MSG)
        except Exception:
            # مش عارفين — بنعدّي وبنسجّل. شوف التعليق فوق.
            logger.warning('مقدرناش نتأكد من عدد الشركات — فحص العزل '
                           'اتخطى المرة دي', exc_info=True)
            return False
        _tenant_mode_checked = state
        return state == 'unsafe'



# جداول مشتركة بين كل الشركات — لو اتفلترت هتبقى فاضية للجميع
GLOBAL_TABLES = frozenset({
    'organizations', 'skill_nodes', 'badges', 'store_items',
    'quest_templates', 'stripe_events', 'levels', 'titles',
    'permissions', 'role_permissions', 'dld_transactions', 'dld_area_stats',
})

_tenant = threading.local()


class TenantContextMissing(RuntimeError):
    """
    اتعمل استعلام من غير ما نعرف الشركة.

    بنرمي استثناء بدل ما نرجّع بيانات غير مفلترة: الفشل الصاخب
    أرحم من تسريب صامت.
    """


def set_tenant(org_id):
    _tenant.org_id = org_id
    # ⚠️ الشركة لازم تتبلّغ للقاعدة كمان، مش للتطبيق بس.
    #
    # الفلترة في `_ScopedQuery` بتحمي المسارات اللي بتعدّي عليها. RLS
    # بيحمي **كل** حاجة — راوت نسي الـscoped query، أو حد وصل
    # لـPostgREST مباشرة. عشان RLS يشتغل لازم القاعدة تعرف الشركة،
    # والطريقة الوحيدة لده هي توكن لكل طلب.
    #
    # بيتنادى هنا مش في `require_auth` عشان أي مسار تاني بيغيّر
    # الشركة (سكربتات، مهام خلفية) ياخد نفس المعاملة تلقائيًا.
    with contextlib.suppress(Exception):
        db_client.db.set_org(org_id)


def get_tenant():
    # اسم الخاصية داخلي — عمود القاعدة اسمه TENANT_COLUMN
    return getattr(_tenant, 'org_id', None)


def clear_tenant():
    _tenant.org_id = None
    # ⚠️ التنظيف ده **مش شكلي**. الخيوط في جونيكورن بتتعاد استخدامها،
    # فتوكن الطلب اللي فات بيفضل على العميل بتاع الخيط لو مامسحناش.
    # يعني طلب من غير توثيق بعده على نفس الخيط كان هيستعلم بشركة
    # المستخدم اللي قبله.
    with contextlib.suppress(Exception):
        db_client.db.set_org(None)


def run_with_tenant(org_id, callback, *args):
    """Carry the request's company into background work, then clear it."""
    previous = get_tenant()
    try:
        set_tenant(org_id)
        return callback(*args)
    finally:
        set_tenant(previous)


_org_cache = {}          # user_id -> (org_id, expires_at)
_org_cache_lock = threading.Lock()
_ORG_CACHE_TTL = 300


def _org_for_user(user_id):
    """
    شركة المستخدم من سجل الموظف، بكاش ٥ دقايق.

    الجدول ده مشترك (مش متفلتر) عشان البيضة والفرخة: محتاجين
    نعرف الشركة عشان نفلتر، فمينفعش الاستعلام ده يتفلتر.
    """
    now_ts = time.time()
    with _org_cache_lock:
        hit = _org_cache.get(user_id)
        if hit and hit[1] > now_ts:
            return hit[0]
    org = None
    # مع RLS: جدول الموظفين نفسه محتاج سياق عشان يتقري (البيضة والفرخة) —
    # على سيرفر بشركة واحدة بندّيله الشركة الافتراضية
    if MULTI_TENANT and not get_tenant():
        _d = tenant_default()
        if _d:
            set_tenant(_d)
    with contextlib.suppress(Exception):
        res = db_client.db.table('employees').select(
            TENANT_COLUMN).eq('id', user_id).limit(1).execute()
        if res.data:
            org = res.data[0].get(TENANT_COLUMN)
    with _org_cache_lock:
        _org_cache[user_id] = (org, now_ts + _ORG_CACHE_TTL)
        if len(_org_cache) > 2000:
            for k, v in list(_org_cache.items()):
                if v[1] < now_ts:
                    _org_cache.pop(k, None)
    return org


class _ScopedQuery:
    """
    بيلفّ باني استعلامات PostgREST ويضمن إن فلتر الشركة موجود.

    ليه لفّ بدل ما نضيف .eq وقت البناء؟ عشان الفلتر لازم يتحط
    وقت execute() — كده مفيش نداء لاحق لـ.eq() يقدر يشيله أو
    يغيّره (شوف اختبار test_explicit_org_id_cannot_be_overridden).
    """

    __slots__ = ('_q', '_org', '_write', '_filtered')

    def __init__(self, q, org_id):
        object.__setattr__(self, '_q', q)
        object.__setattr__(self, '_org', org_id)
        object.__setattr__(self, '_write', None)
        object.__setattr__(self, '_filtered', False)

    def _wrap(self, result):
        """
        كل حاجة بترجّع باني لازم تفضل ملفوفة.

        ⚠️ الافتراض إن الباني بيرجّع `self` **غلط**: postgrest-py
        بترجّع كائن جديد من .select() و.insert() وغيرهم. لو لفّينا
        بشرط الهوية بس، السلسلة بتهرب بعد أول نداء والفلتر ما
        بيتحطش — من غير أي خطأ ظاهر.
        """
        if result is object.__getattribute__(self, '_q'):
            return self
        # الباني بيتعرف بإن عنده execute — الردود النهائية مالهاش
        if hasattr(result, 'execute'):
            wrapped = _ScopedQuery(result, object.__getattribute__(self, '_org'))
            object.__setattr__(wrapped, '_write', object.__getattribute__(self, '_write'))
            object.__setattr__(wrapped, '_filtered', object.__getattribute__(self, '_filtered'))
            return wrapped
        return result

    @property
    def params(self):
        return object.__getattribute__(self, '_q').params

    @params.setter
    def params(self, value):
        # Support explicit null placement without allowing a caller to replace
        # company or other filters, including already sealed single() queries.
        q = object.__getattribute__(self, '_q')
        def unchanged(p):
            return [(k, v) for k, v in p.multi_items() if k != 'order']
        if unchanged(q.params) != unchanged(value):
            raise ValueError('Only query ordering may be replaced')
        q.params = value

    def __getattr__(self, name):
        q = object.__getattribute__(self, '_q')
        org = object.__getattribute__(self, '_org')
        attr = getattr(q, name)
        if not callable(attr):
            # PostgREST's .not_ property returns a builder, just like a method.
            # Keep its chain scoped until execute() adds the company filter.
            return self._wrap(attr)

        def call(*a, **k):
            # الكتابة بتتختم بالشركة قبل ما تروح للقاعدة
            if name in ('insert', 'upsert', 'update') and a:
                a = (_stamp(a[0], org),) + a[1:]
            elif name in ('insert', 'upsert', 'update') and 'json' in k:
                k = {**k, 'json': _stamp(k['json'], org)}
            # نتجاهل أي محاولة لتمرير organization_id يدويًا — السياق هو المرجع
            if name == 'eq' and a and a[0] == TENANT_COLUMN:
                return self
            if name in ('single', 'maybe_single'):
                # These terminal builders also lack eq(); seal the company filter first.
                q.eq(TENANT_COLUMN, org)
            wrapped = self._wrap(attr(*a, **k))
            if name in ('insert', 'upsert') and isinstance(wrapped, _ScopedQuery):
                object.__setattr__(wrapped, '_write', name)
            if name in ('single', 'maybe_single') and isinstance(wrapped, _ScopedQuery):
                object.__setattr__(wrapped, '_filtered', True)
            return wrapped

        return call

    def execute(self, *a, **k):
        q = object.__getattribute__(self, '_q')
        org = object.__getattribute__(self, '_org')
        if object.__getattribute__(self, '_write') in ('insert', 'upsert') or object.__getattribute__(self, '_filtered'):
            # postgrest-py insert builders have no eq(); payload is already stamped.
            # RLS rejects upsert conflicts against another organization's row.
            return q.execute(*a, **k)
        return q.eq(TENANT_COLUMN, org).execute(*a, **k)


def _stamp(payload, org_id):
    """بيحط org_id على صف أو قائمة صفوف."""
    if isinstance(payload, list):
        return [{**row, TENANT_COLUMN: org_id} for row in payload]
    if isinstance(payload, dict):
        return {**payload, TENANT_COLUMN: org_id}
    return payload


class _ClientProxy:
    def __init__(self, attr):
        self._attr = attr

    def _target(self):
        return getattr(db_client, self._attr)

    def table(self, name, *a, **k):
        q = self._target().table(name, *a, **k)
        if not MULTI_TENANT or name in GLOBAL_TABLES:
            return q
        org = get_tenant() or self._fallback_org()
        if not org:
            raise TenantContextMissing(
                f"استعلام على '{name}' من غير سياق شركة"
            )
        return _ScopedQuery(q, org)

    @staticmethod
    def _fallback_org():
        """كرون/ويبهوك/خيط خلفي على سيرفر بشركة واحدة → سياقها (والتوكن بتاعها للقاعدة)."""
        org = tenant_default() if MULTI_TENANT else None
        if org:
            set_tenant(org)
        return org

    def rpc(self, *a, **k):
        # الدوال جوّه القاعدة بتقرا الشركة من الـJWT — لازم يبقى فيه سياق قبل النداء
        if MULTI_TENANT and not get_tenant():
            self._fallback_org()
        return self._target().rpc(*a, **k)

    def __getattr__(self, name):
        return getattr(self._target(), name)


db = _ClientProxy('db')
supabase = _ClientProxy('supabase_auth')
supabase_auth = supabase

# ══════════════════════════════════════════════════════════════════
#  اختيار مخزن حد المعدّل — 'memory' (لكل عامل) أو 'db' (مشترك)
# ══════════════════════════════════════════════════════════════════
#
#  ⚠️ الافتراضي كان `memory` **دايمًا**، والإنتاج شغّال
#  `gunicorn -w 4` (شوف Dockerfile و Procfile). كل عامل عنده قاموس
#  مستقل في ذاكرته، فالحد الفعلي كان **أربع أضعاف** الرقم المكتوب
#  على المسار — و`env.example` مكتوب فيه `RATE_LIMIT_BACKEND=memory`
#  كمان، فحتى اللي بيقرا الإعدادات مش هياخد باله.
#
#  الرقم اللي المبرمج بيكتبه لازم يبقى هو الرقم اللي بيحصل. الاعتماد
#  على إن حد يفتكر يظبط متغيّر بيئة عشان الحماية تشتغل صح = الحماية
#  هتفضل مكسورة في صمت لحد ما حد يقيسها.
#
#  الافتراضي بقى بيتحدد من البيئة: الإنتاج → `db` (مشترك بين
#  العمّال عبر `check_rate_limit`)، وأي حاجة تانية → `memory`
#  (سريع، ومفيش داعي لضرب القاعدة في التطوير).
#
#  الضبط الصريح في `.env` بيغلب الاتنين — مش بنشيل التحكم، بنصلّح
#  الافتراضي بس.
_RATE_LIMIT_DEFAULT = (
    'db' if os.getenv('FLASK_ENV', '').strip().lower() == 'production'
    else 'memory'
)
#  ⚠️ القيمة **الفاضية** بتاخد الافتراضي كمان. `os.getenv(k, d)`
#  بيرجّع `''` لو المتغيّر موجود وفاضي — مش `d`. و`''` مش بتساوي
#  `'db'`، فسطر زي `RATE_LIMIT_BACKEND=` في `.env` كان هيرجّعنا
#  لـmemory في الإنتاج من غير أي علامة.
RATE_LIMIT_BACKEND = (
    (os.getenv('RATE_LIMIT_BACKEND') or '').strip().lower()
    or _RATE_LIMIT_DEFAULT
)

# ==================== Auth & RBAC Middleware ====================

# ──────────────── Auth + Rate Limit in-memory caches (Perf) ────────────────
# JWT token verification cache: avoids a Supabase HTTP call on every request.
# TTL is short (5 min) so revoked sessions don't linger long.
_token_cache = {}             # token_str -> (user_id, user_obj, expires_at)
_token_cache_lock = threading.Lock()

#  ⚠️ كان ٣٠٠ ثانية (٥ دقايق) — والرقم ده كان بيكلّف نداء شبكة
#  لـSupabase **كل دقيقتين** في القياس الحقيقي (١٤٣ نداء في
#  ٥٠٠٠ سطر لوج). السبب إن جونيكورن شغّال ٤ workers، وكل واحد
#  عنده الكاش ده لوحده — فتوكن واحد بيتحقق منه ٤ مرات كل TTL.
#  والواجهة بتنده `/api/my/notifications` كل ١٥ ثانية، فالطلب
#  اللي بيصادف انتهاء الكاش بياخد ٤٠٠ مللي بدل ٥.
#
#  الأمان مش بيتأثر لسببين:
#    ١. السقف تحت (`_cap_by_token_exp`) بيقصّ الكاش على `exp`
#       بتاع التوكن نفسه — يعني توكن منتهي **مايعديش** مهما كان TTL.
#    ٢. قفل الحساب بيتفحص من `_is_user_locked` بكاش ٣٠ ثانية،
#       فمنع موظف من النظام لسه بيتم في نص دقيقة زي ما كان.
_TOKEN_CACHE_TTL = int(os.getenv('TOKEN_CACHE_TTL', 2700))   # 45 min
_TOKEN_CACHE_MAX = 1000

#  ⚠️ الفشل لازم يتكاشش هو كمان — والسبب مقيس مش نظري.
#
#  نداء `auth/v1/user` بيتكلف ٥٠–٦٥ مللي وهو ساخن، و**١,٢٥٧ مللي**
#  لو الاتصال برد (مقابل ٣ مللي للداتابيز المحلية). الكاش الموجب كان
#  موجود، لكن الفشل كان بيرجّع `None` من غير ما يتخزّن — فتوكن منتهي
#  واحد بيعمل نداء شبكة **في كل طلب، للأبد**.
#
#  ده كان بيطلّع ~١,٤٤٠ تراكباك/يوم = واحد كل دقيقة = نفس إيقاع
#  الـpolling بالظبط. عميل واحد بجلسة قديمة كان بيدفع السيرفر
#  للشبكة كل دقيقة، وكل نداء بارد بياخد ثانية وربع.
#
#  TTL السالب **أقصر بكتير** من الموجب: لو حد سجّل دخول من جديد،
#  الرفض مايستمرش أكتر من ٣٠ ثانية.
_TOKEN_NEG_TTL = 30


def _cap_by_token_exp(token, expires_at):
    """
    يقصّ نهاية الكاش على `exp` بتاع التوكن نفسه.

    ⚠️ ده اللي بيخلّي TTL الطويل آمن. من غيره، توكن عمره ساعة
    ممكن يفضل مقبول ٤٥ دقيقة **بعد** ما ينتهي، لأن الكاش عمره
    بيتحسب من لحظة التحقق مش من لحظة إصدار التوكن.

    بنقرا الـpayload بـbase64 من غير أي تحقق من التوقيع — التوقيع
    اتأكد منه Supabase فعلاً قبل ما نوصل هنا، وإحنا بنقرا `exp` بس
    عشان نقصّر الكاش. توكن مش مقروء بيرجّع المدة العادية (مافيش
    فرق عن السلوك القديم).
    """
    try:
        payload = token.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload)).get('exp')
        if exp:
            return min(expires_at, float(exp))
    except Exception:
        logger.debug('عطل مكتوم: exp مش مقروء من التوكن', exc_info=True)
    return expires_at


class AuthVerificationUnavailable(RuntimeError):
    """Authentication could not be checked; never treat it as an invalid session."""


def _verify_token_cached(token):
    """Verify Supabase JWT — uses local cache to avoid network calls per request."""
    if not token:
        return None
    now_ts = time.time()
    with _token_cache_lock:
        entry = _token_cache.get(token)
        if entry and entry[2] > now_ts:
            # `None` مخزّنة = توكن اتأكد إنه باطل. مانضربش الشبكة تاني.
            return None if entry[0] is None else (entry[0], entry[1])
    try:
        user = supabase.auth.get_user(token)
        result = (user.user.id, user.user)
    except Exception as exc:
        # Only a definite rejection belongs in the invalid-token cache. Network,
        # HTTP/2, rate-limit and provider failures must deny access with 503, so
        # clients preserve their session and can retry after recovery.
        if not isinstance(exc, AuthApiError) or exc.status not in (400, 401, 403, 422):
            logger.warning('Authentication provider unavailable (%s)', type(exc).__name__)
            raise AuthVerificationUnavailable('الخدمة غير متاحة مؤقتاً') from exc
        logger.info('Authentication token rejected (%s)', exc.status)
        with _token_cache_lock:
            _token_cache[token] = (None, None, now_ts + _TOKEN_NEG_TTL)
        return None
    with _token_cache_lock:
        _token_cache[token] = (result[0], result[1],
                               _cap_by_token_exp(token, now_ts + _TOKEN_CACHE_TTL))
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
            # One user can have multiple memberships. Keep uid first for invalidation.
            tenant = get_tenant()
            if not tenant and globals().get('MULTI_TENANT', False):
                return f(*args, **kwargs)
            cache_key = (uid, tenant, request.path, request.query_string.decode('utf-8', 'ignore'))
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
                logger.debug('عطل مكتوم في core.py:356', exc_info=True)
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


# ─── كاش الدور ───
# `check_role` كان بيعمل استعلام `employees` على **كل** طلب من غير
# كاش — بينما `_is_user_locked` (٣٠ ثانية) و`_verify_token_cached`
# (٤٥ دقيقة) الاتنين متكاششين. ده كان الوحيد اللي اتنسي، وهو موجود
# على عشرات المسارات.
#
# ٦٠ ثانية: ترقية دور بتاخد أقصاه دقيقة عشان تسري. ولو محتاجة تسري
# فوراً، `invalidate_role_cache(user_id)` بتشيلها على طول.
_role_cache = {}          # user_id -> (role, expires_at)
_role_cache_lock = threading.Lock()
_ROLE_CACHE_TTL = int(os.getenv('ROLE_CACHE_TTL', 60))


def _role_of(user_id):
    """دور المستخدم من الداتابيز، بكاش قصير. '' يعني مش لاقيينه."""
    if not user_id:
        return ''
    now_ts = time.time()
    with _role_cache_lock:
        entry = _role_cache.get(user_id)
        if entry and entry[1] > now_ts:
            return entry[0]
    try:
        r = db.table('employees').select('role').eq(
            'id', user_id).single().execute()
        role = (r.data or {}).get('role') or ''
    except Exception:
        # ⚠️ الفشل **مايتكاششش**. لو الاستعلام وقع، إحنا مش عارفين
        # الدور — مش عارفين إنه مالوش دور. تخزين '' هنا كان معناه
        # إن عطل لحظة واحد يقفل الأدمن بره لدقيقة كاملة.
        logger.warning('تعذّر قراءة دور %s', user_id, exc_info=True)
        return ''
    with _role_cache_lock:
        _role_cache[user_id] = (role, now_ts + _ROLE_CACHE_TTL)
    return role


def invalidate_role_cache(user_id=None):
    """شيل الدور المكاشش — تتنده بعد أي تغيير دور."""
    with _role_cache_lock:
        if user_id:
            _role_cache.pop(user_id, None)
        else:
            _role_cache.clear()


# ⚠️ لازم يبقى 1 في أي نسخة بتشارك مشروع Supabase (الدخول) مع نسخة
# تانية — حساب مالوش سجل موظف في **القاعدة دي** بيترفض. مقفول افتراضياً
# عشان نسخة الصائب ماتتغيّرش.
REQUIRE_EMPLOYEE_ROW = os.getenv('REQUIRE_EMPLOYEE_ROW', '0') == '1'

# Lock-check cache so we don't query the DB on every request
_locked_cache = {}  # user_id -> (is_locked, expires_at)
_locked_cache_lock = threading.Lock()
_LOCKED_CACHE_TTL = 30  # 30s — short so unlock takes effect quickly


def _is_user_locked(user_id):
    """
    بيرجّع سبب المنع كنص، أو None لو الحساب مسموح له.

    ⚠️ **العَلَمين لازم يتفحصوا مع بعض.** الجدول فيه `is_locked`
    و`is_active`، والتوثيق كان بيفحص `is_locked` **بس** — يعني حساب
    `is_active = false` بيدخل عادي ويشوف كل حاجة.

    ده مش افتراضي: حساب `test` كان `is_active = false` وكان بيجيب
    `/api/leads` بـ`is_admin_view: true` على كل الـ١٠,٤٩١ ليد.
    وقتها كان حساب واحد، بس القاعدة نفسها غلط — أول ما توقف موظف من
    الواجهة (وهي بتكتب `is_active = false`) هو بيفضل داخل لحد ما حد
    يفتكر يقفل العَلَم التاني كمان.

    الرجوع نص مش بوليان عشان الرسالة تفرق: «مقفول» بيتفهم إن فيه
    إجراء تأديبي، و«موقوف» إن الحساب اتشال من الخدمة. المستخدم اللي
    بيتصل بالأدمن محتاج يقول الجملة الصح.
    """
    if not user_id:
        return None
    now_ts = time.time()
    with _locked_cache_lock:
        entry = _locked_cache.get(user_id)
        if entry and entry[1] > now_ts:
            return entry[0]
    try:
        # ⚠️ `limit(1)` مش `single()`: `single()` على صف مش موجود بيرمي
        # استثناء، والاستثناء تحت بيفتح — يعني حساب **مالوش سجل موظف
        # خالص** كان بيعدّي كإنه مسموح.
        rows = db.table('employees').select('is_locked, is_active').eq(
            'id', user_id).limit(1).execute().data or []
        row = rows[0] if isinstance(rows, list) and rows else (
            rows if isinstance(rows, dict) else {})
        if not row and REQUIRE_EMPLOYEE_ROW:
            # نسخة بتشارك مشروع الدخول مع نسخة تانية (عميل تجريبي على
            # نفس Supabase بتاع ديمو برق): حساب اتعمل هناك بيعدّي
            # التوكن هنا عادي. من غير الفحص ده، أي حد عنده حساب في
            # الديمو يقدر يفتح بيانات العميل.
            reason = 'الحساب ده مش موجود في النظام'
        elif row.get('is_locked'):
            reason = 'حسابك مقفول — تواصل مع الأدمن لفتحه'
        # ⚠️ `is False` بالتحديد مش `not`: لو العمود مش موجود في الرد
        # (سكيما قديمة، أو `select` اتغيّر) القيمة بتبقى None — ووقتها
        # `not None` كان هيقفل **كل** الموظفين بره النظام.
        elif row.get('is_active') is False:
            reason = 'حسابك موقوف — تواصل مع الأدمن'
        else:
            reason = None
    except Exception:
        # الفشل بيفتح مش بيقفل: عطل في القراءة مايمنعش الفريق من
        # الشغل. القفل الحقيقي بيتفحص تاني بعد ٣٠ ثانية.
        logger.warning('فحص حالة الحساب %s فشل — سمحنا بالمرور', user_id,
                       exc_info=True)
        reason = None
    with _locked_cache_lock:
        _locked_cache[user_id] = (reason, now_ts + _LOCKED_CACHE_TTL)
    return reason


def _invalidate_lock_cache(user_id):
    with _locked_cache_lock:
        _locked_cache.pop(user_id, None)


# ═══════════════════════════════════════════════════════════════════
#  أجهزة الحساب — ٤ لكل حساب
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ السبب اللي الحتة دي اتكتبت عشانه:
#
#  حدود المعدّل (rate_limit) كانت متحسبة **لكل حساب**. الموظف اللي فاتح
#  النظام على الموبايل والكمبيوتر مع بعض كان الجهازين بياكلوا حصة بعض —
#  والنتيجة 429 على جهاز منهم، والشاشة بتقف من غير أي رسالة مفهومة.
#  ده بالظبط شكل «الحساب مش بيفتح على أكتر من جهاز».
#
#  دلوقتي المفتاح فيه رقم الجهاز، فكل جهاز عنده حصته. والحد ٤ أجهزة
#  للحساب (LRU) عشان الحصة الكلية تفضل معروفة مش مفتوحة.
#
#  ومهم: ده **مابيمنعش** دخول من أي جهاز. الجهاز الخامس بيزقّ أقدم
#  واحد بره وبيشتغل عادي — الحد على التتبّع والحصة، مش على الدخول.
MAX_DEVICES_PER_ACCOUNT = int(os.getenv('MAX_DEVICES_PER_ACCOUNT', 4))

_device_seen = {}                     # (user_id, device_id) -> آخر كتابة
_device_seen_lock = threading.Lock()
_DEVICE_TOUCH_TTL = 300               # نكتب في القاعدة كل ٥ دقايق للجهاز


def _device_of(req):
    """رقم الجهاز من الهيدر — منظّف ومحدود الطول."""
    raw = (req.headers.get('X-Device-Id') or '').strip()
    if not raw:
        return 'web'
    # حروف/أرقام/شرط بس، و٦٤ حرف كحد أقصى — القيمة دي بتدخل مفتاح
    # كاش وصف في القاعدة، فمابنسيبش العميل يبعت أي طول أو أي محتوى.
    cleaned = re.sub(r'[^A-Za-z0-9_-]', '', raw)[:64]
    return cleaned or 'web'


def _register_device(user_id, device_id, user_agent=''):
    """يسجّل الجهاز ويشذّب اللي زاد عن الحد — بالتهدئة ومن غير ما يعطّل الطلب."""
    if not device_id or device_id == 'web':
        return
    now_ts = time.time()
    key = (user_id, device_id)
    with _device_seen_lock:
        if now_ts - _device_seen.get(key, 0) < _DEVICE_TOUCH_TTL:
            return
        _device_seen[key] = now_ts
        if len(_device_seen) > 5000:
            cutoff = now_ts - _DEVICE_TOUCH_TTL
            for k in [k for k, v in list(_device_seen.items()) if v < cutoff]:
                _device_seen.pop(k, None)

    def _write():
        with contextlib.suppress(Exception):
            db.rpc('touch_account_device', {
                'p_employee': user_id, 'p_device': device_id,
                'p_ua': (user_agent or '')[:300],
                'p_max': MAX_DEVICES_PER_ACCOUNT,
            }).execute()

    threading.Thread(target=_write, daemon=True).start()


# ═══════════════════════════════════════════════════════════════════
#  إعدادات على مستوى النظام (app_settings)
# ═══════════════════════════════════════════════════════════════════
#
#  كاش ٣٠ ثانية عن قصد: المفاتيح دي بتتقرا في مسارات ساخنة (كل سحب
#  ليدز بيسأل عن وضع الوكيل)، والتغيير بيبان في نص دقيقة — مقبول
#  لمفتاح بيتغيّر مرات معدودة في اليوم.
_settings_cache = {}                  # key -> (value, expires_at)
_settings_lock = threading.Lock()
_SETTINGS_TTL = 30


def get_setting(key, default=None, fresh=False):
    """يقرا مفتاح إعدادات (JSONB). بيرجّع default لو مش موجود أو القراءة وقعت.

    ⚠️ الكاش ٣٠ ثانية **لكل عملية** (gunicorn فيه ٤ workers): كاتب على worker مابيشيلش كاش الباقيين. أي كود بيعمل «اقرا ← عدّل ← اكتب»
    على قايمة/كائن مشترك **ممنوع** يستخدم القراية المكاشة — استخدم `update_setting` (قراية طازة + compare-and-swap) أو `fresh=True`."""
    now_ts = time.time()
    if not fresh:
        with _settings_lock:
            hit = _settings_cache.get(key)
            if hit and hit[1] > now_ts:
                return hit[0]
    value = default
    try:
        r = db.table('app_settings').select('value').eq('key', key).limit(1).execute()
        if r.data:
            got = r.data[0].get('value')
            if got is not None:
                value = got
    except Exception:
        # ⚠️ الجدول ممكن مايكونش اتعمل لسه (الترحيل بيتشغّل بعد النشر).
        # بنرجّع الافتراضي ومانكسرش المسار — ومانكاششش الفشل، عشان أول
        # ما الترحيل يعدّي القيمة تبان على طول.
        logger.debug('get_setting(%s) فشل — رجّعنا الافتراضي', key, exc_info=True)
        return default
    with _settings_lock:
        _settings_cache[key] = (value, now_ts + _SETTINGS_TTL)
    return value


def set_setting(key, value, user_id=None):
    """يكتب مفتاح إعدادات ويشيله من الكاش فورًا."""
    db.table('app_settings').upsert({
        'key': key, 'value': value,
        'updated_at': datetime.utcnow().isoformat(),
        'updated_by': user_id,
    }).execute()
    with _settings_lock:
        _settings_cache.pop(key, None)


# ═══════════════════════════════════════════════════════════════════
#  وضع الوكيل — active / observe
# ═══════════════════════════════════════════════════════════════════
#
#  observe معناها: صائب بيقرا ويحلّل ويقترح زي ما هو، لكن **مابيحرّكش
#  ولا ليد**. لا توزيع تلقائي ولا سحب من تحت إيد الموظف.
#
#  ⚠️ الفحص ده لازم يتحط عند **كل** نقطة بتغيّر assigned_to تلقائيًا،
#  مش عند الاقتراح. الاقتراح مش هو اللي بيوجع — التنفيذ هو.
AGENT_MODES = ('active', 'observe')


def agent_mode():
    """وضع الوكيل الحالي. الافتراضي observe — الوضع الآمن."""
    v = get_setting('agent_mode') or {}
    mode = (v.get('mode') if isinstance(v, dict) else v) or 'observe'
    return mode if mode in AGENT_MODES else 'observe'


def agent_is_observing():
    """True = ممنوع أي توزيع أو سحب تلقائي دلوقتي."""
    return agent_mode() == 'observe'


# ═══════════════════════════════════════════════════════════════════
#  صلاحية قسم التسويق — استثناء **بالشخص** مش بالدور
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ ليه ده مش `check_role` عادي:
#
#  المطلوب إن التسويق يبان لمحمد العدل ويتقفل عن أميرة — **والاتنين
#  `manager`**. فأي فحص بالدور هيدّي الاتنين نفس النتيجة، ولا طريقة
#  تفرّق بينهم غير الشخص نفسه.
#
#  البدايل اللي اترفضت:
#    · ترقية العدل لأدمن → بيديله سجل الأدمن والفوترة وقاعدة
#      البيانات كمان. صلاحية أوسع بكتير من اللي المطلوب.
#    · كتابة الإيميلات في الكود → أي تغيير في الفريق محتاج نشر.
#
#  القايمة في `app_settings` فبتتغيّر من غير نشر. الأدمن والمالك
#  داخلين دايمًا من غير ما يتكتبوا فيها.
#
#  ⚠️ ده بيقفل **بيانات الإنفاق** (المصروف، تكلفة المحادثة، النقرات)
#  ومش بيقفل المشاريع كمرجع — `/api/projects` سايبها لأن قايمة
#  المشاريع بتتعرض في فورم إضافة الليد لكل المندوبين. قفلها كان
#  هيكسّر إضافة الليدز من غير ما تكون ليها علاقة بالتسويق.
def marketing_allowed_ids():
    """أرقام الموظفين المسموح لهم بالتسويق (زيادة على الأدمن والمالك)."""
    v = get_setting('marketing_access') or {}
    ids = v.get('employee_ids') if isinstance(v, dict) else None
    return [str(x) for x in ids] if isinstance(ids, list) else []


def can_see_marketing(user_id):
    """الأدمن والمالك دايمًا، وأي حد مضاف صراحةً في `marketing_access`."""
    if _role_of(user_id) in ('admin', 'owner'):
        return True
    return str(user_id) in marketing_allowed_ids()


def require_marketing(f):
    """ديكوريتر: 403 لو مش مسموح له بالتسويق."""
    @wraps(f)
    @require_auth
    def wrapped(*args, **kwargs):
        if not can_see_marketing(request.user_id):
            return error_response('قسم التسويق مقفول على حسابك', 403)
        return f(*args, **kwargs)
    return wrapped


def agent_paused_response():
    """الرد الموحّد لما فعل تلقائي يتمنع بسبب وضع المراقبة."""
    return error_response(
        '⏸️ صائب في وضع المراقبة — التوزيع والسحب متوقّفين. '
        'شغّل «الوضع النشط» من كارت صائب لو عايز الفعل ده يتنفّذ.', 409)


# ═══════════════════════════════════════════════════════════════
#  فرض التحقق بخطوتين
# ═══════════════════════════════════════════════════════════════
#
# ⚠️ **Supabase بتسجّل العامل ومابتمنعش الدخول.** التوكن بعد الدخول
# بكلمة السر بيرجع `aal: aal1` حتى لو المستخدم مفعّل 2FA — القرار
# متروك للتطبيق. اتقاس على الإنتاج ٨ سبتمبر ٢٠٢٦: حساب مفعّل عليه
# 2FA خرج ودخل بكلمة السر لوحدها ودخل عادي.
#
# فميزة الأمان كانت متسجّلة ومش شغّالة — وده أسوأ من غيابها، لأنها
# بتدّي طمأنينة كاذبة.
MFA_REQUIRED_MSG = 'محتاج كود التحقق بخطوتين'


def _jwt_aal(token: str) -> str:
    """بيقرا `aal` من جسم التوكن. القراءة آمنة: التحقق من التوقيع
    بيحصل في `_verify_token_cached` قبل ما نوصل هنا."""
    try:
        body = token.split('.')[1]
        body += '=' * ((4 - len(body) % 4) % 4)
        return json.loads(base64.urlsafe_b64decode(body)).get('aal') or ''
    except Exception:
        # ⚠️ الفشل هنا معناه إن الفرض **بيتعطّل في صمت** — التوكن
        # اللي مش مقروء بيعدّي كأنه مستوى كامل. لازم يبان في اللوج.
        logger.warning('تعذّرت قراءة aal من التوكن — الفرض اتخطّى', exc_info=True)
        return ''


def _has_verified_factor(user) -> bool:
    try:
        factors = getattr(user, 'factors', None)
        if factors is None and isinstance(user, dict):
            factors = user.get('factors')
        for fct in (factors or []):
            status = getattr(fct, 'status', None)
            if status is None and isinstance(fct, dict):
                status = fct.get('status')
            if status == 'verified':
                return True
    except Exception:
        logger.debug('تعذّر قراءة عوامل التحقق', exc_info=True)
    return False


def _verified_workspace(identity):
    from verified_org import bind_member

    return bind_member(identity[0], identity[1])


def mfa_incomplete(token: str, user) -> bool:
    """المستخدم مفعّل 2FA بس التوكن لسه بمستوى كلمة السر وحدها."""
    if BARQ_REQUIRE_MFA:
        return _jwt_aal(token) != 'aal2'
    if not MFA_ENFORCE:
        return False
    return _jwt_aal(token) == 'aal1' and _has_verified_factor(user)


# مفتاح إطفاء للطوارئ. لو حصل عطل في شاشة الكود والفريق اتقفل،
# `MFA_ENFORCE=0` في `.env` بيرجّع السلوك القديم في ثانية.
MFA_ENFORCE = (os.getenv('MFA_ENFORCE', '1') or '1').strip().lower() in ('1', 'true', 'yes')


def request_token() -> str:
    """توكن الطلب: Bearer (الواجهة القديمة/التطبيق/الكرون) أو كوكي الجلسة المحمية (واجهة /app)."""
    h = request.headers.get('Authorization', '')
    if h:
        return h.replace('Bearer ', '')
    return request.cookies.get('__Host-sa_at', '')


def require_auth(f):
    """Verifies the JWT token and attaches user to request context (cached)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request_token()
        if not token:
            return error_response('No token provided', 401)
        try:
            result = _verify_token_cached(token)
        except AuthVerificationUnavailable as exc:
            return error_response(str(exc), 503)
        if not result:
            return error_response('انتهت صلاحية الجلسة — سجل دخول مرة تانية', 401)
        # A review identity has no employee row. Fail closed even if a new route
        # accidentally bypasses the isolated review request middleware.
        from mobile_review import is_review_user
        if is_review_user(result[1]):
            return error_response('Isolated review access only', 403)
        # ⚠️ الترتيب هنا مهم. الشركة لازم تتحدد **قبل** أي استعلام
        # بيعدّي من البروكسي، وإلا بيرمي TenantContextMissing.
        # `_is_user_locked` بيستعلم عن employees، فلو اتنادى الأول
        # مفيش حد يقدر يدخل النظام أصلاً.
        #
        # الشركة بتتحدد من سجل الموظف — مش من أي حاجة جاية من العميل.
        # لو جت من الطلب، أي حد يقدر يقرا بيانات شركة تانية بتغيير رقم.
        if BARQ_STRICT_ORG:
            if not MULTI_TENANT:
                return error_response(_TENANT_MODE_MSG, 503)
            if not _verified_workspace(result):
                return error_response('حسابك مش مربوط بشركة', 403)
        elif MULTI_TENANT:
            org = _org_for_user(result[0])
            if not org:
                return error_response('حسابك مش مربوط بشركة', 403)
            set_tenant(org)
        elif tenant_mode_is_unsafe():
            # أكتر من شركة في القاعدة والعزل مقفول — أي رد هنا
            # هيبقى بيانات مخلوطة. الرفض أرحم.
            return error_response(_TENANT_MODE_MSG, 503)
        # منع الحسابات المقفولة **والموقوفة**. الرسالة جاية من الفحص
        # نفسه عشان تفرّق بين الاتنين.
        blocked = _is_user_locked(result[0])
        if blocked:
            return error_response(blocked, 403)
        # ⚠️ بعد فحص القفل وقبل أي شغل: التوكن بمستوى كلمة السر
        # وحدها مايعديش على حساب مفعّل عليه 2FA. الواجهة بتقرا
        # `code` وتفتح شاشة الكود.
        if mfa_incomplete(token, result[1]):
            resp = jsonify({'status': 'error', 'code': 'mfa_required',
                            'message': MFA_REQUIRED_MSG,
                            'timestamp': datetime.utcnow().isoformat()})
            resp.status_code = 401
            return resp
        request.user_id = result[0]
        request.user = result[1]
        from rental_access import write_block
        access_block=write_block(get_tenant() or os.getenv('DEFAULT_ORG_ID'),request.path,request.method)
        if access_block:
            return jsonify({'status':'error','code':access_block['code'],'message':access_block['message']}),access_block['status']
        denied = _private_lead_guard(result[0])
        if denied:
            return denied
        # الجهاز — بيتقرا من هيدر العميل. لو مش موجود بنستعمل `web`،
        # فالعملاء القدام (ومسارات الكرون) بيشتغلوا زي ما هما.
        request.device_id = _device_of(request)
        _register_device(result[0], request.device_id,
                         request.headers.get('User-Agent', ''))
        # Update last_seen_at (cheap — only every ~60s to avoid DB hammering)
        try:
            now_ts = time.time()
            with _last_seen_lock:
                last = _last_seen_throttle.get(result[0], 0)
                due = now_ts - last > 60
                if due:
                    _last_seen_throttle[result[0]] = now_ts
            if due:
                _gc_last_seen(now_ts)
                # Fire and forget — non-blocking
                threading.Thread(
                    target=_update_last_seen,
                    args=(result[0], request.headers.get('X-App-Build', '')),
                    daemon=True).start()
        except Exception:
            logger.debug('عطل مكتوم في core.py:438', exc_info=True)
        return f(*args, **kwargs)
    return decorated


# ⚠️ مفتاح لكل مستخدم بيفضل للأبد — نفس شكل `_act_role_cache` في
# app.py. النمو بطيء في فريق مبيعات، بس القاموس ده عايش طول عمر
# العملية ومفيش أي حاجة بتشيل منه.
_last_seen_throttle = {}
_last_seen_lock = threading.Lock()


def _gc_last_seen(now_ts):
    """يشيل المداخل اللي عدّى عليها أكتر من ساعة."""
    with _last_seen_lock:
        if len(_last_seen_throttle) <= 5000:
            return
        cutoff = now_ts - 3600
        for k in [k for k, v in list(_last_seen_throttle.items())
                  if v < cutoff]:
            _last_seen_throttle.pop(k, None)


def _update_last_seen(user_id, client_build=None):
    """آخر ظهور + نسخة الواجهة اللي المتصفح شغّال عليها.

    الاتنين بيتكتبوا في نفس الطلب لأنهم بيتحدّثوا مع بعض بنفس التهدئة
    (كل ٦٠ ثانية) — كتابتين منفصلتين معناها ضعف الطلبات على القاعدة
    لنفس الفايدة.
    """
    with contextlib.suppress(Exception):
        payload = {'last_seen_at': datetime.utcnow().isoformat()}
        if client_build:
            payload['client_build'] = str(client_build)[:40]
            payload['client_build_at'] = payload['last_seen_at']
        db.table('employees').update(payload).eq('id', user_id).execute()


# دور `owner` أعلى من `admin` — عنده كل حاجة الأدمن عنده، زائد
# الصلاحيات الحساسة (زي wa.investigate) اللي **مش** بتتدّي للأدمن.
#
# من غير السطر ده، تحويل حسابك لـowner كان هيقفل في وشك كل مسار
# مكتوب فيه @check_role(['admin']) — وهي عشرات المسارات. الترقية
# كانت هتبقى تخفيض.
ROLE_ALIASES = {
    'owner': {'admin'},
    # ⚠️ التيلي سيلز بيرث المندوب — **عن قصد**.
    #
    # كلمة `sales_agent` مكتوبة في ٥١ مكان في الكود: فحوصات
    # صلاحية، فلترة ليدز، توزيع، تارجتات، تقارير. لو الدور الجديد
    # مااتوَرِّثش، كان لازم أعدّل الـ٥١ — وأي واحد أنساه بيبقى باب
    # مقفول في وش التيلي سيلز من غير سبب ظاهر، وهيتكشف لما موظف
    # يشتكي مش لما الكود يتقرا.
    #
    # الوراثة بتدّيه كل حاجة المندوب عنده. **الفرق الوحيد** إنه
    # مايقفلش صفقة، وده متحقّق منه صراحةً عند نقطة القفل نفسها
    # (`deals.close`) مش هنا — استثناء واحد صريح أوضح من ٥١ سماح
    # متفرّق.
    'telesales': {'sales_agent'},
}

# الأدوار اللي بتشتغل على الليدز فعلاً — للتوزيع والتارجتات
# والتقارير. المحاسب مش منهم رغم إنه بيشوف الليدز.
SELLING_ROLES = ('sales_agent', 'telesales')

# كل الأدوار الصالحة. أي دور بره القايمة دي مرفوض عند الحفظ —
# من غيرها الأدمن يقدر يكتب أي نص كدور والفحوصات كلها تفشل بصمت.
VALID_ROLES = ('sales_agent', 'telesales', 'accountant',
               'manager', 'admin', 'owner')

# مين يقدر يمنح مين. الأدمن **مايقدرش** يعمل owner (تصعيد
# صلاحية)، والمدير مايقدرش يعمل أدمن ولا owner.
ROLE_GRANTS = {
    'owner':   set(VALID_ROLES),
    'admin':   {'sales_agent', 'telesales', 'accountant', 'manager', 'admin'},
    'manager': {'sales_agent', 'telesales', 'accountant'},
}


def check_role(roles):
    """
    Enforces specific roles for access control.

    الدور بيتقارن بنفسه وبالأدوار اللي بيرثها (شوف ROLE_ALIASES).
    يعني `owner` بيعدّي من أي فحص مكتوب لـ`admin`.
    """
    def decorator(f):
        @wraps(f)
        @require_auth
        def decorated(*args, **kwargs):
            role = _role_of(request.user_id)
            if not role:
                return error_response('غير مصرّح لك بالوصول لهذه الصفحة', 403)
            effective = {role} | ROLE_ALIASES.get(role, set())
            if not effective & set(roles):
                return error_response('غير مصرّح لك بالوصول لهذه الصفحة', 403)
            return f(*args, **kwargs)
        return decorated
    return decorator


# ═══════════════════════════════════════════════════════════════
#  الحسابات — حسين وحده
# ═══════════════════════════════════════════════════════════════
#
# طلب حسين (٤ سبتمبر ٢٠٢٦): محدش يضيف ولا يمسح ولا يعدّل في أي
# حساب غيره هو. والسبب واقعة حقيقية — دور ريم اتحوّل من
# `sales_agent` لـ`admin` بالغلط من شاشة تعديل الموظف، وفضلت
# شايفة ليدز الفريق كله لحد ما اتكشف من سجل التدقيق.
#
# ⚠️ الفحص هنا **مش** بالدور. `check_role(['admin'])` كان بيسمح
# لأي أدمن — وعددهم بيزيد — وده بالظبط اللي حصل. الهوية بتتقارن
# بالإيميل من قاعدة البيانات.
#
# الإيميل بيتظبط من البيئة عشان ما يبقاش مدفون في الكود: لو
# حسين غيّر إيميله أو سلّم النظام لحد تاني، السطر ده في `.env`
# هو اللي بيتعدّل مش الكود.
ACCOUNTS_OWNER_EMAIL = (os.getenv('ACCOUNTS_OWNER_EMAIL')
                        or 'hussein@al-saeb-crm.online').strip().lower()

# الرسالة اللي بيشوفها أي حد تاني. حسين طلبها بالنص.
ACCOUNTS_OWNER_MSG = ('🔒 إضافة وتعديل وقفل الحسابات لمالك النظام وحده — كلّم حسين')


def is_accounts_owner(user_id: str) -> bool:
    """هل المستخدم ده ليه حق التحكم في الحسابات؟

    الدور `owner` أو صاحب النظام بإيميله. الاتنين مقصودين:
    الإيميل بيضمن إن حسين مايتقفلش أبدًا حتى لو دوره اتغيّر
    بالغلط، والدور بيخلّي الصلاحية تنتقل مع الرتبة من غير ما
    نعدّل كود لكل مالك جديد.
    """
    if not user_id:
        return False
    try:
        row = db.table('employees').select('email, role').eq(
            'id', user_id).single().execute()
        data = row.data or {}
        if (data.get('role') or '').strip().lower() == 'owner':
            return True
        email = (data.get('email') or '').strip().lower()
        return bool(email) and email == ACCOUNTS_OWNER_EMAIL
    except Exception:
        # ⚠️ الفشل بيقفل مش بيفتح. لو القراءة وقعت، الرد «مش إنت»
        # أسوأ حاجة فيه إن حسين نفسه يتقفل دقيقة — والعكس معناه
        # إن أي حد يعدّل الحسابات وقت عطل في الداتابيز.
        logger.warning('فشل التأكد من هوية صاحب الحسابات', exc_info=True)
        return False


# ═══════════════════════════════════════════════════════════════
# الفرق الخاصة — طلب حسين (٢٢ سبتمبر ٢٠٢٦)
# ═══════════════════════════════════════════════════════════════
# «عايز اخلي كام موظف مع بعض والأونر بس هما اللي يوزعوا عليهم،
# وأي حد برّه الفريق مايشوفش الليد.»
#
# فريق خاص = صف في `teams` عليه `is_private`، وأعضاؤه = الموظفين
# اللي `team_id` بتاعهم بيشاور عليه. الليد «خاص» لو متعيّن لعضو.
#
#   • المالك بس يشوف ليدز الفريق ويوزّع عليه.
#   • العضو يشوف ليداته هو بس (زي أي مندوب).
#   • أي حد تاني — **حتى الأدمن والمانيجر** — الليد بالنسبة له مش موجود.
#
# ⚠️ المنع في السيرفر مش في الواجهة: الفحص على مسارات
# `/api/leads/<id>/…` كلها جوّه `require_auth` نفسه، فأي مسار ليد
# جديد بيتحمي لوحده من غير ما حد يفتكر.
_private_cache = {'ids': None, 'exp': 0.0}
_private_lock = threading.Lock()
_PRIVATE_TTL = 30


def private_team_member_ids():
    """أعضاء كل الفرق الخاصة النشطة (set من النصوص). بكاش ٣٠ ثانية.

    ⚠️ الفشل بيرمي، مش بيرجّع فاضي: «مفيش فرق خاصة» معناها «كله
    مكشوف»، فعطل لحظة كان هيفتح ليدز الفريق للكل.
    """
    now_ts = time.time()
    with _private_lock:
        if _private_cache['ids'] is not None and _private_cache['exp'] > now_ts:
            return _private_cache['ids']
    teams = db.table('teams').select('id').eq('is_private', True).eq(
        'is_active', True).execute().data or []
    ids = set()
    if teams:
        rows = db.table('employees').select('id').in_(
            'team_id', [t['id'] for t in teams]).execute().data or []
        ids = {str(r['id']) for r in rows}
    with _private_lock:
        _private_cache['ids'] = ids
        _private_cache['exp'] = now_ts + _PRIVATE_TTL
    return ids


def invalidate_private_teams():
    with _private_lock:
        _private_cache['ids'] = None


def hidden_lead_owner_ids(user_id):
    """الموظفين اللي ليدزهم مخفية عن `user_id`. فاضية للمالك."""
    ids = private_team_member_ids()
    if not ids or is_accounts_owner(user_id):
        return set()
    return ids - {str(user_id)}


def deny_private_assign(user_id, target_id):
    """رد رفض لو `user_id` مش المالك وبيوزّع على عضو فريق خاص، وإلا None."""
    if not target_id:
        return None
    try:
        if str(target_id) in private_team_member_ids() and not is_accounts_owner(user_id):
            return error_response('الموظف ده في فريق خاص — التوزيع عليه للمالك بس', 403)
    except Exception:
        logger.error('تعذّر فحص الفريق الخاص', exc_info=True)
        return error_response('تعذّر التأكد من الصلاحية — جرّب تاني', 503)
    return None


_LEAD_PATH = re.compile(r'^/api/(?:admin/)?leads/([0-9a-fA-F-]{36})(?:/|$)')


def _private_lead_guard(user_id):
    """٤٠٤ لو المسار على ليد متعيّن لعضو فريق خاص والطالب مش مسموح له."""
    m = _LEAD_PATH.match(request.path or '')
    if not m:
        return None
    try:
        hidden = hidden_lead_owner_ids(user_id)
        if not hidden:
            return None
        row = db.table('leads').select('assigned_to').eq('id', m.group(1)).limit(1).execute().data or []
    except Exception:
        logger.error('تعذّر فحص خصوصية الليد', exc_info=True)
        return error_response('تعذّر التأكد من الصلاحية — جرّب تاني', 503)
    if isinstance(row, dict):
        row = [row]
    if row and str(row[0].get('assigned_to') or '') in hidden:
        return error_response('الليد غير موجود', 404)
    return None


# ⚠️ **تحميل الداتا مقفول على المالك** — طلب حسين (٧ سبتمبر ٢٠٢٦):
# «أي حد يضيف عادي بس ميحملش أي داتا من السيستم». الإضافة
# والتعديل زي ما هما؛ التصدير بس هو اللي اتشال.
#
# نفس فحص الهوية بتاع الحسابات (`is_accounts_owner`) — الصلاحيتين
# لنفس الشخص، وفحص واحد أضمن من اتنين بيفرقوا مع الوقت. الرسالة
# مختلفة عشان الموظف يفهم إنه ممنوع من التحميل مش من الشاشة.
DATA_OWNER_MSG = '🔒 تحميل البيانات لمالك النظام وحده'


def require_data_owner(f):
    """Decorator: تصدير/تحميل بيانات النظام للمالك وحده."""
    @wraps(f)
    @require_auth
    def wrapped(*args, **kwargs):
        if not is_accounts_owner(request.user_id):
            return error_response(DATA_OWNER_MSG, 403)
        return f(*args, **kwargs)
    return wrapped


# ═══════════════════════════════════════════════════════════════
#  إدارة الحسابات — الأونر والأدمن والمدير
# ═══════════════════════════════════════════════════════════════
#
#  ⚠️ ده **توسيع مقصود** لقرار ٤ سبتمبر.
#
#  القرار القديم كان: الحسابات لحسين وحده، بعد واقعة ريم (دورها
#  اتحوّل لـ`admin` بالغلط وفضلت شايفة ليدز الفريق كله يومين).
#  الفحص وقتها اتعمل **بالهوية مش بالدور** عشان الأدمن ما يقدرش
#  يوسّع الصلاحية لنفسه.
#
#  حسين طلب الفتح للأدمن والمدير (٩ سبتمبر ٢٠٢٦). واللي بيخلّي
#  ده آمن دلوقتي — وماكانش موجود في سبتمبر — حاجتين اتبنوا بعدها:
#
#    ١. `ROLE_GRANTS` — مين يقدر يمنح مين. الأدمن **مايقدرش**
#       يعمل `owner`، والمدير مايقدرش يعمل `admin` ولا `owner`.
#       يعني تصعيد الصلاحية لنفسه مقفول عند نقطة المنح.
#
#    ٢. `_can_manage_employee` في `app.py` — مين يقدر يتصرف في
#       مين. بيمنع المدير من قفل أو مسح الأونر، وبيمنع الأدمن من
#       التصرف في الأونر. الحماية دي بتشتغل على **كل** مسار
#       (قفل، فتح، مسح، تعديل).
#
#  يعني الواقعة اللي سبّبت القفل الأصلي مقفولة دلوقتي من مكانها
#  الصح — عند المنح والتصرف — مش بمنع الوصول للشاشة كلها.
#
#  ⚠️ **تحميل البيانات وكشف أرقام العملاء فضلوا للأونر وحده.**
#  `is_accounts_owner` لسه هي الحارس بتاعهم (`require_data_owner`
#  وقناع الأرقام). التوسيع ده للحسابات بس — طلب حسين كان صريح:
#  «أي حد يضيف عادي بس ميحملش أي داتا من السيستم».
ACCOUNTS_MANAGER_ROLES = ('owner', 'admin', 'manager')

ACCOUNTS_DENIED_MSG = ('🔒 إدارة الحسابات للأونر والأدمن والمدير — '
                       'كلّم حسين لو محتاج صلاحية')


def can_manage_accounts(user_id: str) -> bool:
    """هل المستخدم ده يقدر يضيف/يعدّل/يقفل/يمسح حسابات؟

    الأونر بالهوية (إيميل أو دور) دايمًا، زائد الأدمن والمدير
    بالدور. حدود **مين** يقدر يتصرف في **مين** بتتحدد في
    `_can_manage_employee` مش هنا.
    """
    if not user_id:
        return False
    if is_accounts_owner(user_id):
        return True
    return _role_of(user_id) in ACCOUNTS_MANAGER_ROLES


def require_accounts_owner(f):
    """Decorator: إدارة الحسابات — الأونر والأدمن والمدير.

    الاسم فضل زي ما هو عشان مانلمسش ٥ مسارات مستخدماه، بس السلوك
    اتوسّع. الحدود الحقيقية عند `_can_manage_employee`.
    """
    @wraps(f)
    @require_auth
    def wrapped(*args, **kwargs):
        if not can_manage_accounts(request.user_id):
            return error_response(ACCOUNTS_DENIED_MSG, 403)
        return f(*args, **kwargs)
    return wrapped


# حقول ممنوع تتخزن نص صريح في سجل التدقيق.
# من غير الإخفاء ده، أي تغيير باسورد بيخلي كلمة السر مكتوبة في
# admin_audit_log — وده سجل بيتقرا من الأدمن وبيتصدّر في التقارير.
_SECRET_FIELDS = (
    'password', 'passwd', 'pwd', 'secret', 'token', 'api_key', 'apikey',
    'authorization', 'auth', 'credential', 'private_key', 'access_token',
    'refresh_token', 'client_secret', 'otp', 'pin', 'card', 'cvv', 'iban',
)


def _redact(obj, _depth=0):
    """بيستبدل قيم الحقول الحسّاسة بعلامة، مع الحفاظ على الشكل."""
    if _depth > 6:
        return '***'
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(s in str(k).lower() for s in _SECRET_FIELDS):
                out[k] = '***REDACTED***'
            else:
                out[k] = _redact(v, _depth + 1)
        return out
    if isinstance(obj, list):
        return [_redact(v, _depth + 1) for v in obj[:50]]
    return obj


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
                    # ⚠️ `_client_ip()` مش الهيدر الخام: سجل التدقيق
                    # اللي بيسجّل عنوان كتبه المُدقَّق عليه بنفسه
                    # مالوش قيمة كدليل.
                    'ip_address':  _client_ip(),
                    'user_agent':  request.headers.get('User-Agent', '')[:500],
                    'details': {
                        'method': request.method,
                        'path':   request.path,
                        'body':   _redact(request.get_json(silent=True) or {}),
                    },
                }).execute()
            except Exception:
                logger.debug('عطل مكتوم في core.py:536', exc_info=True)
            return response
        return decorated
    return decorator


# ملحوظة: RATE_LIMIT_BACKEND متعرّف فوق (سطر ~220). كان متكرر هنا
# وبيدهس الأول — بقايا من نقل النواة. التعريف الواحد أعلاه هو المرجع.
#
# 'memory' (لكل عامل، سريع، للتطوير) أو 'db' (مشترك، للإنتاج).
# مع gunicorn -w 4، وضع memory بيسمح بأربع أضعاف الحد قبل ما يمنع.
# لازم RATE_LIMIT_BACKEND=db في الإنتاج.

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

            # ══════════════════════════════════════════════════════
            #  ⚠️ الحصة **لكل حساب** — الجهاز اتشال من المفتاح.
            # ══════════════════════════════════════════════════════
            #
            #  الشكل القديم كان:
            #
            #      endpoint = '%s@%s' % (endpoint_key, request.device_id)
            #
            #  والغرض منه معقول: الموظف اللي فاتح على الموبايل
            #  والكمبيوتر كان الجهازين بياكلوا حصة بعض ويرجّعوا 429،
            #  وشكلها للمستخدم إن الشاشة واقفة.
            #
            #  المشكلة إن `request.device_id` بيتقرا من هيدر
            #  `X-Device-Id` (شوف `_device_of`) — يعني **العميل هو
            #  اللي بيحدده**، ومحدش بيتحقق منه. فأي حد مسجّل دخول
            #  يبعت قيمة جديدة كل طلب بياخد حصة نضيفة كل مرة، والحد
            #  بيتلغي بالكامل. مش تخفيف — إلغاء: `X-Device-Id: 1`،
            #  `2`، `3`... بلا نهاية.
            #
            #  ده بيخلي كل `@rate_limit` في النظام حلية شكلية،
            #  والمسارات اللي بتحميها هي بالظبط الغالية: إضافة
            #  الليدز، كشف أرقام العملاء، الرفع، الرسايل.
            #
            #  حاجة العميل بيحددها = مايصحّش تدخل مفتاح الحصة. خلاص.
            #  الحد بقى لكل حساب، وده معنى «حد المعدّل» أصلاً.
            #
            #  ⚠️ لو موظف حقيقي بجهازين وصل 429، الحل إنك ترفع
            #  `max_per_min` على المسار ده — **مش** إنك ترجّع الهيدر
            #  في المفتاح. الأرقام الحالية (٣٠/دقيقة وفوق) واسعة
            #  لدرجة إن بني آدم واحد بجهازين مايوصلهاش.
            endpoint = endpoint_key

            if RATE_LIMIT_BACKEND == 'db':
                # Negative-cache: skip DB if recently throttled
                cache_key = (uid, endpoint)
                now_ts = time.time()
                with _rate_throttle_lock:
                    retry_at = _rate_throttle_cache.get(cache_key)
                if retry_at and retry_at > now_ts:
                    return error_response('Rate limit exceeded', 429)
                allowed = _rate_limit_db(uid, endpoint, max_per_min)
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
            key = (uid, endpoint)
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


# ═══════════════════════════════════════════════════════════════════
#  بناء فلاتر PostgREST بأمان
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ الثغرة اللي اتقفلت هنا:
#
#      q.or_(f'name.ilike.%{search}%,phone.ilike.%{search}%')
#
#  `.eq()` و`.ilike()` بيبعتوا القيمة كبارامتر منفصل، فالمكتبة
#  بتترميزها والمستخدم مايقدرش يخرج منها. لكن `.or_()` **مختلفة**:
#  اللي بيتبعت هو **تعبير الفلتر كامل** كنص واحد. يعني الفاصلة
#  والقوس والنقطة بقوا محارف بناء، والبحث الجاي من المستخدم بيتحط
#  جواهم خام.
#
#  كلمة بحث زي:
#      x,assigned_to.not.is.null
#  كانت بتضيف شرط جديد على الاستعلام. والقوس بيقفل مجموعة الـor
#  ويفتح غيرها. النتيجة: المستخدم بيتحكم في منطق الاستعلام مش في
#  قيمة البحث بس.
#
#  الحل: PostgREST بيسمح بتغليف القيمة بعلامتي تنصيص مزدوجة، وجواها
#  المحارف الخاصة بتتقرا كنص عادي (المطلوب تهريب `\` و`"` بس).
#  فبنغلّف **كل** قيمة، ومابنسيبش أي نص مستخدم يتشابك خام في تعبير.
#
#  ليه دالة مشتركة مش تصليح في كل موضع؟ لأن دي نفس فلسفة غلاف
#  عزل المستأجرين فوق: ١٠ مواضع لو صلّحناهم واحد واحد، الحادي عشر
#  اللي هيتكتب بكرة هينسى. الدالة بتخلّي الصح هو **الأسهل**.

def pgrst_lit(value) -> str:
    """
    قيمة واحدة مغلّفة وجاهزة للحقن في تعبير فلتر PostgREST.

    >>> pgrst_lit('ahmed')          '"ahmed"'
    >>> pgrst_lit('x,role.eq.admin')  '"x,role.eq.admin"'   ← نص، مش شرط
    """
    s = '' if value is None else str(value)
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def or_ilike(columns, term) -> str:
    """
    تعبير `or=` بيدوّر على `term` في كل الأعمدة، غير حساس لحالة الأحرف.

    `columns` لازم تكون أسماء أعمدة ثابتة مكتوبة في الكود — مش جاية
    من المستخدم. الجاي من المستخدم هو `term` بس، وهو المغلّف.

    ملاحظة: `%` و`_` اللي المستخدم يكتبهم بيفضلوا محارف بدل في
    LIKE — ده سلوك البحث الأصلي وسايبينه زي ما هو. الحقن هو اللي
    اتقفل، مش الأنماط.
    """
    pattern = pgrst_lit(f'%{term}%')
    return ','.join(f'{col}.ilike.{pattern}' for col in columns)


# ==================== Common Response Helpers ====================

def success_response(data, message="Success", status=200):
    return jsonify({
        'status': 'success',
        'message': message,
        'data': data,
        'timestamp': datetime.utcnow().isoformat()
    }), status

def error_response(message, status=400):
    if status >= 500 and sys.exc_info()[1] is not None:
        # Keep the caught exception until the response reporter runs.
        g.server_error_exception = sys.exc_info()[1]
    return jsonify({
        'status': 'error',
        'message': message,
        'timestamp': datetime.utcnow().isoformat()
    }), status


# ==================== ترقيم الصفحات الموحّد ====================
#
# النظام فيه اسمين للحاجة الواحدة: `/api/leads` بياخد `per_page`،
# و`/api/feed` و`/api/admin/audit-log` بياخدوا `limit`. اللي كان
# بيكتب `?limit=5` على leads بياخد ٢٠ صف **في صمت** — مفيش خطأ ولا
# تحذير، رد غلط وخلاص. الديكوريتر ده بيخلّي الاتنين مرادفين في أي
# مسار بيستخدمه.
#
# ⚠️ السقف مش تجميلي: من غيره `?limit=999999` بيسحب الجدول كله في
# طلب واحد — إسقاط خدمة من سطر عنوان.
#
# القيم الغلط (نص، سالب، صفر) بترجع للافتراضي بدل ما ترمي 500:
# `int('abc')` كان بيوقّع المسار، والزائر مايقدرش يفرّق بين عطل
# في السيرفر وبين إنه كتب حاجة غلط.

PAGE_SIZE_DEFAULT = 20
PAGE_SIZE_MAX = 200


def paginated(default=PAGE_SIZE_DEFAULT, max_size=PAGE_SIZE_MAX):
    """
    بيحط `request.page` و`request.per_page` و`request.page_range`.

        @app.route('/api/things')
        @require_auth
        @paginated()
        def list_things():
            r = db.table('things').select('*', count='exact') \
                  .range(*request.page_range).execute()
            return paginated_response(r.data, r.count)

    بيقبل `per_page` و`limit` — الأول له الأولوية لو الاتنين اتبعتوا.
    """
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            def _clamp(name, raw, fallback, lo, hi):
                if raw in (None, ''):
                    return fallback
                try:
                    return max(lo, min(hi, int(raw)))
                except (TypeError, ValueError):
                    logger.debug('قيمة %s غير صالحة (%r) — استخدمنا %s',
                                 name, raw, fallback)
                    return fallback

            page = _clamp('page', request.args.get('page'), 1, 1, 100_000)

            raw_pp, src = request.args.get('per_page'), 'per_page'
            if raw_pp in (None, ''):
                raw_pp, src = request.args.get('limit'), 'limit'
            per_page = _clamp(src, raw_pp, default, 1, max_size)

            request.page = page
            request.per_page = per_page
            request.page_range = ((page - 1) * per_page, page * per_page - 1)
            return f(*args, **kwargs)
        return wrapper
    return deco


def paginated_response(rows, total=None, message='Success', **extra):
    """رد موحّد لأي قايمة مقسّمة صفحات."""
    page = getattr(request, 'page', 1)
    per_page = getattr(request, 'per_page', PAGE_SIZE_DEFAULT)
    return success_response({
        'items': rows,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': ((total + per_page - 1) // per_page) if total else None,
        'has_more': (total is not None and page * per_page < total),
        **extra,
    }, message)



# ==================== XP Configuration ====================


# ─────────────────────────────────────────────────────────────
# بنية تحتية مشتركة: إيميل، ويب هوك، إشعارات، حد معدّل بالـIP.
# اتنقلت من app.py عشان الوحدات تقدر تستخدمها من غير استيراد دائري.
# ─────────────────────────────────────────────────────────────
SMTP_HOST = os.getenv('SMTP_HOST', '')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
SMTP_USER = os.getenv('SMTP_USER', '')
SMTP_PASS = os.getenv('SMTP_PASS', '')
SMTP_FROM = os.getenv('SMTP_FROM', SMTP_USER)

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
        # ⚠️ الكتم هنا كان **صامت** فوق العطل التحت: الفلترة كانت
        # بتستبعد كل الويبهوكس، وحتى لو حصل استثناء مكانش بيتسجّل.
        # `quiet` بيكتم زي ما هو بس بيسيب أثر في اللوج — فشل ويبهوك
        # مايصحّش يوقّف تسجيل ليد، بس مايصحّش يختفي كمان.
        with quiet('إرسال الويبهوكس الصادرة'):
            import requests as req_lib
            #  ⚠️ `events` **مكانش في الـselect**.
            #
            #  الحلقة تحت بتقرا `wh.get('events')` — وطالما العمود
            #  مش متطلوب، PostgREST مابيرجّعهوش، فالقيمة `None` →
            #  `[]` → الشرط بيتحقق دايماً → `continue` على **كل** صف.
            #
            #  النتيجة: مفيش ولا ويبهوك اتبعت ولا مرة، لتمن أنواع
            #  أحداث (`deal_closed`, `lead.created`, `whatsapp.inbound`,
            #  `employee_checkin` …). وزرار «اختبار» في الواجهة
            #  (`/api/webhooks/<id>/test`) كان بيرجّع نجاح وميوصلش
            #  حاجة — لأنه بينده الدالة دي، مش بيبعت بنفسه.
            #
            #  العمود معرّف `TEXT[] NOT NULL DEFAULT ARRAY['*']` في
            #  السكيما، يعني الافتراضي «كل الأحداث» — وده اللي كان
            #  المفروض يشتغل من اليوم الأول.
            rows = db.table('webhooks').select('url,secret,events').eq(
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
                # بيتفحص كل مرة مش وقت الإضافة بس — الدومين ممكن يتغيّر يشاور على عنوان داخلي بعدين
                bad = webhook_url_problem(wh.get('url'))
                if bad:
                    logger.warning('webhook اتمنع (%s): %s', bad, str(wh.get('url'))[:120])
                    continue
                req_lib.post(wh['url'], data=body, headers=headers, timeout=5, allow_redirects=False)

    threading.Thread(target=_fire, daemon=True).start()


def webhook_url_problem(url: str) -> str | None:
    """سبب رفض لينك webhook، أو None لو آمن.

    ⚠️ تقرير المراجعة (٥ أكتوبر ٢٠٢٦): الـwebhook كان بيقبل أي لينك يبدأ بـhttp —
    يعني ممكن يتوجّه لـ127.0.0.1 أو شبكة الدوكر (postgrest:3000) أو
    169.254.169.254، والسيرفر نفسه هو اللي يبعت الطلب. دلوقتي: https بس، والدومين
    لازم يحلّ لعناوين عامة كلها — ومفيش متابعة redirect (ممكن يحوّل لعنوان داخلي).
    """
    import ipaddress
    import socket
    try:
        u = urllib.parse.urlsplit((url or '').strip())
    except ValueError:
        logger.info('webhook: لينك مش صالح اترفض')
        return 'اللينك مش صالح'
    if u.scheme != 'https' or not u.hostname:
        return 'لازم يبقى لينك https كامل'
    if u.username or u.password:
        return 'مايتكتبش يوزر وباسورد جوّه اللينك'
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except OSError:
        logger.info('webhook: دومين مابيتحلّش اترفض: %s', u.hostname)
        return 'الدومين ده مش موجود'
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if not ip.is_global or ip.is_multicast:
            return 'اللينك بيوصل لعنوان داخلي — مش مسموح'
    return None


_ip_rate_bucket: dict[tuple, list] = {}
_ip_rate_lock = threading.Lock()


# ═══════════════════════════════════════════════════════════════════
#  عدد البروكسيات الموثوقة قدّام التطبيق
# ═══════════════════════════════════════════════════════════════════
#
#  ⚠️ الشكل القديم كان بياخد **أول** قيمة في `X-Forwarded-For`:
#
#      return request.headers.get('X-Forwarded-For').split(',')[0]
#
#  والهيدر ده بيكتبه العميل. nginx **بيضيف** عليه مابيستبدلوش
#  (`$proxy_add_x_forwarded_for`)، يعني اللي بيبعت
#      X-Forwarded-For: 9.9.9.9
#  بيوصل للتطبيق كـ `9.9.9.9, <عنوانه الحقيقي>` — وأول قيمة هي
#  اللي هو كتبها.
#
#  النتيجة: كل الحدود المبنية على الـIP كانت بلا قيمة. المهاجم
#  بيغيّر الهيدر كل طلب فبياخد دلو جديد في كل مرة:
#    • `pwreset` (٥/دقيقة) → قصف إيميلات إعادة تعيين بلا حد
#    • `webhook_lead` (٦٠/دقيقة) → تخمين مفتاح الويبهوك بلا حد
#    • `feeds` (١٢/دقيقة) → سحب المخزون كامل
#    • `clientlog` (٢٠/دقيقة) → ملء القرص
#
#  الصح: العد **من الشمال**. آخر قيمة هي اللي كتبها أقرب بروكسي
#  ليك — ودي القيمة الوحيدة اللي العميل مايقدرش يزوّرها. مع بروكسي
#  واحد (nginx زي ما هو في nginx-files.conf)، القيمة اللي عايزينها
#  هي الأخيرة.
#
#  `TRUSTED_PROXY_COUNT=0` معناها التطبيق مكشوف مباشرةً — وقتها
#  الهيدر بيتجاهل تماماً ونعتمد على `remote_addr` بس.
_TRUSTED_PROXIES = int(os.getenv('TRUSTED_PROXY_COUNT', '1') or 1)


def _client_ip() -> str:
    """
    عنوان العميل الحقيقي — مش اللي هو بيدّعيه.

    بيرجّع القيمة رقم `TRUSTED_PROXY_COUNT` من **آخر** السلسلة،
    لأن دي أول قيمة كتبها بروكسي بتوثق فيه.
    """
    if _TRUSTED_PROXIES <= 0:
        # مفيش بروكسي موثوق — أي `X-Forwarded-For` جاي من العميل
        # نفسه ومالوش أي قيمة.
        return request.remote_addr or 'unknown'

    chain = [p.strip() for p in
             request.headers.get('X-Forwarded-For', '').split(',')
             if p.strip()]
    if not chain:
        return request.remote_addr or 'unknown'

    # مع بروكسي واحد: آخر واحدة. مع اتنين: اللي قبل الأخيرة. إلخ.
    idx = len(chain) - _TRUSTED_PROXIES
    if idx < 0:
        # السلسلة أقصر من عدد البروكسيات المعلَن — إعداد غلط أو
        # طلب داخلي. بناخد أقدم قيمة موجودة؛ هي على الأقل اتكتبت
        # من حاجة جوّه الشبكة مش من العميل.
        idx = 0
    return chain[idx]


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


# ═══════════════════════════════════════════════════════════════
#  لغة الموظف
# ═══════════════════════════════════════════════════════════════
#
# الواجهة بتترجم في المتصفح، فالسيرفر مكانش محتاج يعرف اللغة خالص.
# الإشعارات كسرت الافتراض ده: بتروح من هنا لتليفون الموظف على طول،
# فالموظف الإنجليزي كان بيلاقي واجهة إنجليزي وإشعارات عربي.
#
# الاختيار بيتحفظ من نفس زرار اللغة (`/api/me/language`)، والكاش
# قصير زي كاش الدور — التبديل بيبان في أول إشعار بعد دقيقة.
_lang_cache = {}
_lang_cache_lock = threading.Lock()
_LANG_TTL = 60


def lang_of(employee_id) -> str:
    """'en' لو الموظف مختار إنجليزي، وإلا 'ar'."""
    if not employee_id:
        return 'ar'
    now_ts = time.time()
    with _lang_cache_lock:
        hit = _lang_cache.get(employee_id)
        if hit and hit[1] > now_ts:
            return hit[0]
    lang = 'ar'
    try:
        row = db.table('employees').select('language').eq(
            'id', employee_id).single().execute()
        if ((row.data or {}).get('language') or 'ar').lower() == 'en':
            lang = 'en'
    except Exception:
        # العمود ممكن يكون لسه ما اترحّلش. العربي هو الافتراضي
        # الصح هنا — مش خطأ يوقف الإشعار.
        logger.debug('تعذّر قراءة لغة الموظف', exc_info=True)
    with _lang_cache_lock:
        _lang_cache[employee_id] = (lang, now_ts + _LANG_TTL)
    return lang


def invalidate_lang_cache(employee_id=None):
    with _lang_cache_lock:
        if employee_id:
            _lang_cache.pop(employee_id, None)
        else:
            _lang_cache.clear()


def send_push_to_employee(employee_id: str, title: str, body: str, url: str = '/agent',
                          *, staff_presence=False, staff_activity=False):
    """ابعت Push Notification لموظف محدد (كل أجهزته)."""
    # الترجمة هنا مش عند الـ٢٥ موضع اللي بينده: تلت الإشعارات نصها
    # مش مكتوب عند النداء أصلاً (جاي من lead_watchdog أو
    # sales_targets أو من صف في الداتابيز)، فالمكان ده هو الوحيد
    # اللي بيشوفهم كلهم.
    org_id = get_tenant() or tenant_default()
    original_title, original_body = title, body
    with contextlib.suppress(Exception):
        _lang = lang_of(employee_id)
        if _lang == 'en':
            import push_i18n
            title = push_i18n.translate_push(title, _lang)
            body = push_i18n.translate_push(body, _lang)
    vapid_private = os.getenv('VAPID_PRIVATE_KEY', '')
    vapid_email = os.getenv('VAPID_EMAIL', 'mailto:admin@al-saeb-crm.online')

    def _send():
        sent_mobile_tokens = set()
        from push_i18n import mobile_preview
        mobile_title, mobile_body = mobile_preview(
            original_title, original_body, lang_of(employee_id),
            staff_activity=staff_activity)
        # Staff events may name the employee. Other previews use fixed text,
        # so customer names, phone numbers and messages stay private.
        if staff_presence:
            mobile_title, mobile_body = title, body
        mobile_data = {'url': url, 'employee_id': str(employee_id)}
        # ── تطبيق الأندرويد ──
        # ⚠️ التطبيق بيسجّل توكن FCM في جدول `device_tokens` (عن طريق
        # /api/me/push-token)، والدالة دي كانت بتقرا من
        # `push_subscriptions` بس. يعني أي حد نزّل التطبيق كان بيسجّل
        # جهازه في جدول **ماحدش بيقراه** — الإشعار مابيتبعتش خالص،
        # ومابيفشلش كمان عشان يبان. جدولين لنفس الغرض، والمرسل شايف
        # واحد بس.
        try:
            for row in (db.table('device_tokens').select(
                    'token, platform').eq(
                    'employee_id', employee_id).execute().data or []):
                if not row.get('token') or row['token'] in sent_mobile_tokens:
                    continue
                sent_mobile_tokens.add(row['token'])
                # ⚠️ `send_push` مش `send_fcm_push`: بيوجّه حسب شكل
                # التوكن. توكنات Expo الجديدة (`ExponentPushToken[…]`)
                # بتروح لخدمة Expo، والتوكنات القديمة (٤ أجهزة أندرويد
                # مسجّلة) بتفضل على Firebase — فمحدش بيقف عن استقبال
                # الإشعارات لحد ما يحدّث التطبيق.
                res = firebase_client.send_push(
                    device_token=row['token'], title=mobile_title,
                    body=mobile_body, data=mobile_data)
                # توكن ميت = امسحه. من غير ده الجدول بيتملا توكنات
                # لأجهزة اتشالت أو نسخ تطبيق قديمة، والسيرفر بيفضل
                # يحاول يبعتلها كل ساعة للأبد ويملا اللوج أخطاء.
                #   NotRegistered      → التطبيق اتشال أو التوكن اتغيّر
                #   SenderId mismatch  → التوكن من مشروع فايربيز تاني
                #   DeviceNotRegistered → نفس المعنى بس من خدمة Expo
                err = str(res.get('error') or '')
                if not res.get('ok') and (
                        'NotRegistered' in err or 'SenderId mismatch' in err
                        or 'DeviceNotRegistered' in err
                        or 'Requested entity was not found' in err):
                    with contextlib.suppress(Exception):
                        db.table('device_tokens').delete().eq(
                            'token', row['token']).execute()
                    logger.info('Removed an expired mobile notification token')
                elif not res.get('ok'):
                    logger.warning('Mobile notification was not accepted by provider')
        except Exception:
            logger.debug('عطل مكتوم في core.py:774', exc_info=True)

        try:
            subs = db.table('push_subscriptions').select('*').eq(
                'employee_id', employee_id).execute()
            for row in (subs.data or []):
                platform = row.get('platform') or 'web'
                if platform in ('android', 'ios'):
                    device_token = row.get('device_token')
                    if device_token and device_token not in sent_mobile_tokens:
                        sent_mobile_tokens.add(device_token)
                        res = firebase_client.send_push(
                            device_token=device_token,
                            title=mobile_title,
                            body=mobile_body,
                            data=mobile_data,
                        )
                        if not res.get('ok'):
                            logger.warning('Legacy mobile notification was not accepted by provider')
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
                    except WebPushException as exc:
                        # A temporary network/provider/signing failure is not
                        # an expired subscription. Keep it for future events.
                        status = getattr(getattr(exc, 'response', None), 'status_code', None)
                        if status in (404, 410):
                            with contextlib.suppress(Exception):
                                db.table('push_subscriptions').delete().eq(
                                    'id', row['id']).execute()
                        else:
                            logger.warning('Web notification rejected (status=%s); subscription retained', status)
        except Exception:
            logger.debug('عطل مكتوم في core.py:813', exc_info=True)
    def _scoped_send():
        run_with_tenant(org_id, _send)
    threading.Thread(target=_scoped_send, daemon=True).start()


# ─── طبقة الـXP المشتركة (اتنقلت من app.py: بيستخدمها app والوحدات) ───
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
        logger.debug('عطل مكتوم في core.py:840', exc_info=True)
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


# ═══════════════════════════════════════════════════════════════════
#  الصلاحيات المسمّاة (role → permission)
# ═══════════════════════════════════════════════════════════════════
#  اتنقلت من app.py لـcore عشان الموديولات (modules/*.py) تقدر
#  تستخدمها. استيرادها من app.py مباشرةً بيعمل دورة استيراد لأن
#  app.py هو اللي بيسجّل الـblueprints.

def _my_role():
    """دور المستخدم الحالي — بيتقرا مرة واحدة لكل طلب."""
    from flask import g
    role = getattr(g, '_alsaeb_role', None)
    if role is None:
        # نفس كاش `check_role` — كان استعلام منفصل هنا، فالطلب اللي
        # عليه `@check_role` وبينده `_my_role` جوّه كان بيستعلم مرتين.
        role = _role_of(getattr(request, 'user_id', None))
        g._alsaeb_role = role
    return role


def has_permission(user_id: str, perm_code: str) -> bool:
    """Check role→permission via the role_permissions table."""
    try:
        role = _role_of(user_id)   # نفس كاش الدور بتاع check_role
        if not role:
            return False
        row = db.rpc('has_permission', {'p_role': role, 'p_permission': perm_code}).execute()
        return bool(row.data)
    except Exception:
        logger.warning('عطل مكتوم — رجّعنا قيمة فاضية (core.py:904)', exc_info=True)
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


# ─── سقف الليدز المفتوحة لكل مندوب ───
# اتنقلوا من `app.py` وقت التقسيم: بيستخدمهم فتح الليد (modules/leads.py)
# وحجز الليد في app.py. في آخر الملف عشان `_env_num` يكون متعرّف.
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


NO_CHANGE = object()

def update_setting(key, fn, default=None, user_id=None, retries=40):
    """تعديل ذري لمفتاح إعدادات: قراية طازة (من غير كاش) ← fn(نسخة) ← كتابة **بشرط** إن الصف ماتغيّرش (compare-and-swap على updated_at).
    لو حد كتب في نفس اللحظة بنعيد من الأول. بيرجّع القيمة الجديدة (أو القديمة لو fn رجّعت NO_CHANGE).

    ده الحل لضياع التحديثات (NEW-W): `get_setting` + `set_setting` على قايمة كانوا بيكتبوا نسخة قديمة من الكاش فوق كتابة worker تاني."""
    import copy
    import random
    for attempt in range(max(1, retries)):
        r = db.table('app_settings').select('value, updated_at').eq('key', key).limit(1).execute()
        row = r.data[0] if r.data else None
        cur = copy.deepcopy(row['value']) if row and row.get('value') is not None else copy.deepcopy(default)
        new = fn(cur)
        if new is NO_CHANGE:
            return cur
        if new is None:
            raise ValueError(f'update_setting({key}): القيمة None ممنوعة (app_settings.value NOT NULL) — استخدم {{}} أو NO_CHANGE')
        now = datetime.utcnow().isoformat()
        if row is None:
            ok = bool(db.table('app_settings').upsert({'key': key, 'value': new, 'updated_at': now, 'updated_by': user_id},
                                                      ignore_duplicates=True).execute().data)
        else:
            ok = bool(db.table('app_settings').update({'value': new, 'updated_at': now, 'updated_by': user_id})
                      .eq('key', key).eq('updated_at', row['updated_at']).execute().data)
        if ok:
            with _settings_lock:
                _settings_cache.pop(key, None)
            return new
        # NEW-AG: ٣٠ مُصدِر متزامن على نفس العدّاد كان ٤ منهم بيفشلوا بعد ٨ محاولات — دلوقتي ٤٠ محاولة وانتظار عشوائي بيزيد مع التعارض
        time.sleep(random.uniform(0, min(0.5, 0.01 * (attempt + 1))))
    raise RuntimeError(f'update_setting({key}): تعارض متكرر — حاول تاني')
