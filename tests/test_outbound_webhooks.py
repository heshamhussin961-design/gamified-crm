"""
الويبهوكس الصادرة (`core.fire_webhooks`).

⚠️ الباج اللي الاختبارات دي بتقفله:

    rows = db.table('webhooks').select('url,secret')...   # `events` ناقص
    for wh in rows:
        events_row = wh.get('events') or []               # دايماً []
        if event not in events_row and '*' not in events_row:
            continue                                       # دايماً بيعدّي

العمود `events` مكانش متطلوب في الـselect، فPostgREST مابيرجّعهوش،
فالفلترة كانت بتستبعد **كل** صف. النتيجة: مفيش ولا ويبهوك اتبعت ولا
مرة، لتمن أنواع أحداث (`deal_closed`, `lead.created`,
`whatsapp.inbound`, `employee_checkin` …).

والأسوأ إن زرار «اختبار» في الواجهة كان بيرجّع نجاح وميوصلش حاجة،
لأنه بينده نفس الدالة دي مش بيبعت بنفسه — يعني مكانش فيه أي طريقة
تكتشف بيها العطل من جوه النظام.

`FakeSupabase` في conftest بيتجاهل أعمدة الـselect، فمينفعش يمسك
الباج ده. عشان كده الاختبارات هنا بتحط بديل بيسجّل الأعمدة فعلاً.
"""

import types

import pytest


class _RecordingChain:
    """بيسجّل الأعمدة المطلوبة ويرجّع صفوف مكتوبة."""

    def __init__(self, rows, log):
        self._rows = rows
        self._log = log

    def select(self, cols):
        self._log.append(cols)
        return self

    def eq(self, *_a, **_k):
        return self

    def execute(self):
        return types.SimpleNamespace(data=self._rows)


class _RecordingDB:
    def __init__(self, rows):
        self.rows = rows
        self.selects = []

    def table(self, _name):
        return _RecordingChain(self.rows, self.selects)


@pytest.fixture
def wh(monkeypatch):
    """
    يركّب `fire_webhooks` بحيث يشتغل **متزامن** ويسجّل الطلبات.

    الدالة الأصلية بتشتغل في ثريد daemon — لو سبناه، الاختبار ممكن
    يخلص قبل ما الثريد يبعت والنتيجة تبقى عشوائية. بنخلّي
    `Thread.start()` ينفّذ الهدف على طول عشان الاختبار يبقى قاطع.
    """
    import core

    posted = []

    def fake_post(url, data=None, headers=None, timeout=None, **_k):
        posted.append({'url': url, 'data': data, 'headers': headers or {}})
        return types.SimpleNamespace(ok=True, status_code=200)

    import requests
    monkeypatch.setattr(requests, 'post', fake_post)

    class _InlineThread:
        def __init__(self, target=None, daemon=None, **_k):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(core.threading, 'Thread', _InlineThread)
    # الدومينات الوهمية هنا (https://h/1) مابتتحلّش — فحص SSRF له اختباراته في test_audit_oct5
    monkeypatch.setattr(core, 'webhook_url_problem', lambda _u: None)

    def _run(rows, event='deal_closed', payload=None):
        db = _RecordingDB(rows)
        import db_client
        monkeypatch.setattr(db_client, 'db', db, raising=False)
        core.fire_webhooks(event, payload or {'id': 'x'})
        return db, posted

    return _run


def test_events_column_is_selected(wh):
    """
    الانحدار الأساسي: `events` لازم يبقى في الـselect.

    من غيره الفلترة تحت بتستبعد كل الصفوف مهما كان إعدادها.
    """
    db, _ = wh([{'url': 'https://h/1', 'secret': '', 'events': ['*']}])
    assert db.selects, 'مفيش أي استعلام اتعمل على webhooks'
    cols = db.selects[0]
    assert 'events' in cols, (
        f"الـselect بيطلب ({cols}) من غير `events` — "
        'الفلترة هتستبعد كل الويبهوكس زي الأول.'
    )


def test_wildcard_webhook_fires(wh):
    """`['*']` هو الافتراضي في السكيما — لازم يستقبل أي حدث."""
    _, posted = wh([{'url': 'https://h/1', 'secret': '', 'events': ['*']}],
                   event='deal_closed')
    assert len(posted) == 1
    assert posted[0]['url'] == 'https://h/1'


def test_matching_event_fires(wh):
    _, posted = wh([{'url': 'https://h/2', 'secret': '',
                     'events': ['lead.created', 'deal_closed']}],
                   event='deal_closed')
    assert len(posted) == 1


def test_non_matching_event_is_skipped(wh):
    """الفلترة لسه شغالة — مش بنبعت كل حاجة لكل حد."""
    _, posted = wh([{'url': 'https://h/3', 'secret': '',
                     'events': ['lead.created']}],
                   event='deal_closed')
    assert posted == []


def test_signature_header_when_secret_set(wh):
    _, posted = wh([{'url': 'https://h/4', 'secret': 'sh',
                     'events': ['*']}])
    assert posted[0]['headers'].get('X-AlSaeb-Signature', '').startswith('sha256=')


def test_no_signature_header_without_secret(wh):
    _, posted = wh([{'url': 'https://h/5', 'secret': '', 'events': ['*']}])
    assert 'X-AlSaeb-Signature' not in posted[0]['headers']


def test_blocked_url_is_never_posted(wh, monkeypatch):
    """لو اللينك بقى بيشاور على عنوان داخلي بعد ما اتضاف — مايتبعتلوش."""
    import core
    monkeypatch.setattr(core, 'webhook_url_problem', lambda _u: 'داخلي')
    _, posted = wh([{'url': 'https://h/1', 'secret': '', 'events': ['*']}])
    assert posted == []
