"""
Pytest fixtures.

Monkey-patches the Supabase client so tests never hit the network.
Each test gets a fresh FakeSupabase instance that records calls and
returns scripted data.
"""

import base64
import contextlib
import json
import os
import sys
import types

import pytest

# ══════════════════════════════════════════════════════════════════
#  إعدادات وهمية عشان `import app` ينجح من غير `.env`
# ══════════════════════════════════════════════════════════════════
#
#  ⚠️ الباج: `app.py` بينشئ عميل Supabase **وقت الاستيراد**
#  (`init_fallback_mode()` في مستوى الموديول). وملفات الاختبار
#  بتستورد `app` في مستواها هي كمان، فالإنشاء ده بيحصل في مرحلة
#  **تجميع** pytest — قبل أي fixture ما تشتغل.
#
#  يعني على نسخة نضيفة من الريبو، `pytest` كان بيقع بـ
#  `SupabaseException: supabase_url is required` في ٥ ملفات وبيوقف
#  التجميع كله. ١١٠٨ اختبار مايشتغلش منهم ولا واحد — من ضمنهم
#  اختبارات أمنية (`test_file_access`, `test_personal_records_access`,
#  `test_feed_xml_injection`).
#
#  والنتيجة إن السويت اللي المفروض يحمي المشروع كان مقفول في وش
#  أي حد جديد وفي وش الـCI، ومحدش واخد باله لأن اللي بيشتغل على
#  الجهاز عنده `.env` أصلاً.
#
#  الاختبارات **مابتلمسش الشبكة** (شوف `FakeSupabase` تحت)، فالقيم
#  دي مجرد حشو عشان مُنشئ العميل يعدّي. المكتبة بتتحقق من إن
#  المفتاح شكله JWT، فبنولّد واحد شكله صح وتوقيعه مالوش أي معنى.
#
#  `setdefault` مقصودة: لو المطوّر مصدّر متغيّراته الحقيقية، بتفضل
#  هي. إحنا بنملا الناقص بس.
def _fake_jwt(role):
    def seg(d):
        return base64.urlsafe_b64encode(
            json.dumps(d).encode()).rstrip(b'=').decode()
    return '%s.%s.%s' % (
        seg({'alg': 'HS256', 'typ': 'JWT'}),
        seg({'role': role, 'iss': 'supabase', 'exp': 9999999999}),
        'test-signature-not-verified',
    )


with contextlib.suppress(Exception):
    from dotenv import load_dotenv
    load_dotenv()

# ⚠️ الاختبارات **مابتبعتش إنذارات حقيقية**. `load_dotenv()` فوق بيحمّل
# `ALERT_WEBHOOK` من `.env` الجهاز، واختبار النسخة الاحتياطية بعت على
# ديسكورد «نسخة قاعدة البيانات طلعت فاضية» يوم ١٢ سبتمبر والنسخ سليمة.
# شوف tests/test_alerts_isolation.py.
os.environ['ALERT_WEBHOOK'] = ''

os.environ.setdefault('SUPABASE_URL', 'https://test.supabase.co')
os.environ.setdefault('SUPABASE_SERVICE_KEY', _fake_jwt('service_role'))
os.environ.setdefault('SUPABASE_ANON_KEY', _fake_jwt('anon'))


class _Chain:
    """Minimal fluent chain that mimics Supabase-py's query builder."""

    def __init__(self, store, op='select'):
        self._store = store
        self._op = op
        self._data = None
        self._filters = {}
        self._single = False

    # ⚠️ postgrest-py بترجّع **كائن جديد** من الميثودز دي، مش self.
    # الـFake كان بيرجّع self، فأخفى باج حقيقي في غلاف عزل
    # المستأجرين: السلسلة كانت بتهرب من الغلاف بعد أول نداء.
    # لازم يفضل مطابق للمكتبة الحقيقية.
    def _fork(self, op=None, data=None):
        c = _Chain(self._store, op or self._op)
        c._data = self._data if data is None else data
        c._filters = dict(self._filters)
        c._single = self._single
        return c

    def select(self, *_a, **_k): return self._fork()
    def insert(self, data):      return self._fork('insert', data)
    def update(self, data):      return self._fork('update', data)
    def delete(self):            return self._fork('delete')
    def upsert(self, data, **_k): return self._fork('upsert', data)

    def eq(self, field, val):     self._filters[field] = val; return self
    def neq(self, *_, **__):      return self
    def gt(self, *_, **__):       return self
    def gte(self, *_, **__):      return self
    def lt(self, *_, **__):       return self
    def lte(self, *_, **__):      return self
    def in_(self, *_, **__):      return self
    def is_(self, *_, **__):      return self

    # postgrest-py بيستخدم `not_` كـ**خاصية** مش دالة:
    #     query.not_.in_('status', [...])
    # لما كانت دالة هنا، أي كود بيستخدم النمط الصح كان بينفجر في
    # الاختبارات بـAttributeError. كل استخدامات المشروع خاصية،
    # فالتحويل ده بيقرّب الفيك من المكتبة الحقيقية.
    @property
    def not_(self):               return self
    def like(self, *_, **__):     return self
    def ilike(self, *_, **__):    return self
    def or_(self, *_, **__):      return self
    def order(self, *_, **__):    return self
    def limit(self, *_, **__):    return self
    def range(self, *_, **__):    return self
    def single(self):             self._single = True; return self

    def execute(self):
        self._store['calls'].append({
            'op': self._op, 'data': self._data, 'filters': self._filters,
        })
        key = self._store['_next_key']
        result = self._store['responses'].pop(key, None) if key else None
        if result is None:
            # Check table-level default responses
            table = self._store.get('last_table')
            if table and table in self._store.get('table_defaults', {}):
                result = {'data': self._store['table_defaults'][table]}
            else:
                result = {'data': self._data if self._op in ('insert', 'update') else None}
        self._store['_next_key'] = None

        data = result.get('data')
        count = result.get('count')
        # postgrest-py: .single() بترجّع صف واحد (كائن) مش قايمة.
        # من غير ده، جدول واحد مايقدرش يخدم استعلامين — واحد بـsingle()
        # للدور وواحد بقايمة للمندوبين — وهي حالة حقيقية في التوزيع.
        if self._single and isinstance(data, list):
            data = data[0] if data else None
        elif count is None and isinstance(data, list):
            count = len(data)
        return types.SimpleNamespace(data=data, count=count)


class _RpcChain:
    def __init__(self, store, name, args):
        self._store = store
        self._name = name
        self._args = args

    def execute(self):
        self._store['rpc_calls'].append({'name': self._name, 'args': self._args})
        payload = self._store['rpc_responses'].get(self._name, {'success': True})
        return types.SimpleNamespace(data=payload)


class _TableQueue:
    def __init__(self, store): self._store = store
    def __call__(self, name):
        self._store['last_table'] = name
        return _Chain(self._store)


class FakeSupabase:
    """Drop-in for the real Supabase client."""

    def __init__(self):
        self._store = {
            'calls':          [],
            'rpc_calls':      [],
            'responses':      {},  # keyed by 'next' marker, optional
            'rpc_responses':  {},
            'table_defaults': {},  # table name → default data for selects
            'last_table':     None,
            '_next_key':      None,
        }
        self.table = _TableQueue(self._store)
        self.auth = types.SimpleNamespace(
            get_user=lambda token: types.SimpleNamespace(
                user=types.SimpleNamespace(id='test-user-id', email='t@test.com'),
            ),
            sign_out=lambda: None,
        )

    def rpc(self, name, args=None):
        return _RpcChain(self._store, name, args or {})

    # --- test helpers ---
    def set_rpc_response(self, name, payload):
        self._store['rpc_responses'][name] = payload

    def set_table_default(self, table_name, data):
        """Set default data returned for SELECT queries on a table."""
        self._store['table_defaults'][table_name] = data

    def calls(self):
        return self._store['calls']

    def rpc_calls(self):
        return self._store['rpc_calls']


@pytest.fixture
def fake_supabase(monkeypatch):
    """Replaces `supabase` symbol in app module with a FakeSupabase."""
    fake = FakeSupabase()

    # ensure load_dotenv doesn't interfere and env vars exist
    import os
    os.environ.setdefault('SUPABASE_URL', 'http://fake')
    os.environ.setdefault('SUPABASE_SERVICE_KEY', 'fake')
    os.environ.setdefault('SUPABASE_ANON_KEY', 'fake-anon')

    # stub the supabase package before app.py imports it
    if 'supabase' not in sys.modules:
        stub = types.ModuleType('supabase')
        stub.create_client = lambda *a, **kw: fake
        stub.Client = object
        sys.modules['supabase'] = stub

    import app  # noqa: E402
    import core  # noqa: E402
    import db_client  # noqa: E402
    monkeypatch.setattr(app, 'supabase', fake, raising=False)
    monkeypatch.setattr(app, 'db', fake, raising=False)
    monkeypatch.setattr(app, 'supabase_auth', fake, raising=False)
    monkeypatch.setattr(db_client, 'db', fake, raising=False)
    monkeypatch.setattr(db_client, 'supabase_auth', fake, raising=False)
    # Clear caches between tests to prevent cross-contamination
    app._token_cache.clear()
    app._locked_cache.clear()
    app._resp_cache.clear()
    app._rate_cache.clear()
    # ⚠️ كاش الدور لازم يتنضّف هو كمان. من غيره، اختبار بيجري
    # بدور `admin` بيسيب `test-user-id` مكاشش كأدمن، والاختبار اللي
    # بعده بيعدّي من `@check_role(['admin'])` غلط — والفشل بيبان في
    # اختبار تاني خالص حسب ترتيب التشغيل.
    core.invalidate_role_cache()
    return fake


# ⚠️ **وضع الوكيل في الاختبارات لازم يكون `active` صراحةً.**
#
# الافتراضي في الإنتاج `observe` — يعني التوزيع والسحب التلقائي
# متوقّفين لحد ما الأدمن يشغّلهم من كارت صائب. لو الاختبارات ورثت
# الافتراضي ده، كل اختبار توزيع كان هيرجّع 409 ويبان كإنه باج في
# التوزيع نفسه، والسبب الحقيقي (مفتاح إعدادات) مش هيبان في الرسالة.
#
# بنحقن القيمة في كاش الإعدادات مباشرةً بدل ما نكتبها في الفيك —
# عشان تشتغل حتى مع اختبار داتابيزه مكسورة عن قصد.
#
# اختبار وضع المراقبة نفسه في `tests/test_agent_mode.py` وبيحقن
# `observe` بنفس الطريقة.
def _seed_agent_mode(mode):
    with contextlib.suppress(Exception):
        import time as _t

        import core
        with core._settings_lock:
            core._settings_cache['agent_mode'] = ({'mode': mode}, _t.time() + 3600)


@pytest.fixture(autouse=True)
def _clear_perf_caches():
    """
    كاشات الأداء بتتنضّف قبل **كل** اختبار.

    ⚠️ `autouse` مقصودة. `tests/test_sales_targets.py` بينده
    `compute_daily_baseline` مباشرةً من غير أي fixture، فكاش الأساس
    كان بيعدّي من اختبار للي بعده: اختبار بداتابيز فاضية بيخزّن
    `no_activity`، والاختبار اللي بعده بداتابيز مكسورة بياخد النتيجة
    المخزّنة بدل `fallback` — ويفشل لأسباب مالهاش علاقة بيه.
    """
    def _clear():
        with contextlib.suppress(Exception):
            import sales_targets
            sales_targets.invalidate_baseline_cache()
        with contextlib.suppress(Exception):
            import core
            core.invalidate_role_cache()
        with contextlib.suppress(Exception):
            import agent_brain
            agent_brain.invalidate_suggestions_cache()
        _seed_agent_mode('active')
    _clear()
    yield
    _clear()


@pytest.fixture
def client(fake_supabase):
    """Flask test client with auth stubbed."""
    import app  # noqa: E402
    app.app.config['TESTING'] = True
    return app.app.test_client()


@pytest.fixture
def admin_supabase(fake_supabase):
    """FakeSupabase configured to pass admin role checks."""
    fake_supabase.set_table_default('employees', {'role': 'admin', 'id': 'test-user-id'})
    return fake_supabase


# ─── مصدر واجهة الأدمن ───────────────────────────────────────────
#
# منطق الواجهة كان بلوك <script> بـ٥٢٠ ك جوّه `templates/admin.html`،
# واتنقل لـ`static/js/app-admin.js` (القالب اتقلّ ٥٥٪ والملف بقى
# قابل للتخزين المؤقت). الاختبارات اللي بتفحص **سلوك** الواجهة كانت
# بتقرا القالب لوحده، فوقعت كلها مع إن ولا سطر كود اتغيّر.
#
# الدالة دي بترجّع الاتنين مع بعض: «الكود اللي بيوصل للمتصفح فعلاً»
# — وده هو السؤال اللي الاختبارات دي بتسأله أصلاً. فأي نقل تاني بين
# الملفين مايكسرش حاجة.
#
# ⚠️ الاختبارات اللي بتفحص **ماركب** (وسم، option، نص في الصفحة)
# لازم تفضل بتقرا `templates/admin.html` لوحده — الماركب مكانه
# القالب، وفحصه في مصدر مدموج بيخفي لو اتحط في الجافاسكربت بالغلط.

# ⚠️ فكسچر مش دالة عادية: `from conftest import ...` كان بيشتغل
# بالصدفة لأن `conftest.py` كان في جذر المشروع (وهو على sys.path).
# بعد ما اتشال، الاستيراد وقع بـModuleNotFoundError — `tests/` نفسها
# مش على المسار. الفكسچر بيوصل عن طريق pytest نفسه فمالوش علاقة
# بالمسارات خالص.

@pytest.fixture
def admin_ui_src():
    """القالب + الجافاسكربت المستخرج منه — كود الواجهة اللي بيتنفّذ."""
    def _read():
        import glob
        parts = []
        with open('templates/admin.html', encoding='utf-8') as fh:
            parts.append(fh.read())
        # ⚠️ لازم تشمل `static/js/inline/` كمان: الـ٩ بلوكات اللي كانت
        # جوّه القالب اتنقلت هناك عشان `script-src-elem` يسيب الـCSP.
        # من غيرها الاختبارات اللي بتدوّر على كود كان inline هتقع من
        # غير ما يكون فيه أي عطل حقيقي — وده حصل فعلاً مرتين.
        # ⚠️ `handlers-generated.js` لازم يبقى هنا: الـ٣١٤ معالج
        # `onclick="..."` اتنقلوا لجواه لما شلنا `unsafe-inline` من
        # الـCSP. الاختبارات اللي بتدوّر على نص المعالج بتلاقيه هنا.
        # ⚠️ `static/js/app-admin.js` اتقسم لـ٦ أجزاء في
        # `static/js/app/` (أغسطس ٢٠٢٦). المسار الثابت القديم كان
        # هيرمي FileNotFoundError ويوقّع كل اختبار بيستخدم الفكسچر
        # دي — والترتيب هنا مهم زي ما هو في الصفحة.
        for path in (sorted(glob.glob('static/js/app/*.js'))
                     + ['static/js/handlers.js',
                        'static/js/handlers-generated.js']
                     + sorted(glob.glob('static/js/inline/*.js'))):
            with open(path, encoding='utf-8') as fh:
                parts.append(fh.read())
        return '\n'.join(parts)
    return _read


# ─── وضع البوتات المتعدّدة ───────────────────────────────────────
#
# ⚠️ `BOT_SINGLE=yusuf` متظبّط على الإنتاج **بقصد**: بيقفل الواتساب
# على بوت واحد بدل تلاتة بيحوّلوا لبعض. القفل ده بيطفّي التوجيه
# بالكلمات والتوجيه من نص الرد — وده بالظبط اللي `test_bot_agents`
# و`test_bot_enhancements` و`test_bot_routing` بيختبروه.
#
# النتيجة: ١٤ اختبار كانوا بيقعوا على السيرفر وبيعدّوا على جهاز
# التطوير — مش لأن الكود مكسور، لأن الاختبار كان بيقرا إعداد البيئة
# بدل ما يحدّد الوضع اللي بيختبره.
#
# الفكسچر دي بتفتح القفل صراحةً للاختبارات اللي محتاجة التوجيه
# شغّال. `test_single_bot.py` عنده فكسچر `locked` بتاعته بتقفله تاني
# لما يكون هو اللي بيختبر القفل نفسه.

@pytest.fixture
def multi_bot(monkeypatch):
    """يفتح قفل البوت الواحد — عشان اختبارات التوجيه بين الشخصيات."""
    import importlib

    import bot_agents
    monkeypatch.delenv('BOT_SINGLE', raising=False)
    importlib.reload(bot_agents)
    # Historical compatibility tests explicitly exercise archived routing code.
    # Production now permanently selects Yusuf; an absent env var cannot restore retired agents.
    monkeypatch.setattr(bot_agents, 'BOT_SINGLE', '')
    yield bot_agents
    importlib.reload(bot_agents)   # رجّع الوضع الحقيقي لباقي الاختبارات
