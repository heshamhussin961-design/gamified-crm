"""
مراقب النظام — التنبيه على التحوّل مش على الحالة.

⚠️ ليه ده مهم: لو المراقب نبّه كل تشغيلة، هيبعت ٩٦ رسالة في اليوم
على نفس العطل. الناس بتبطّل تقرا، وساعتها المراقبة أسوأ من إنها
مش موجودة — لأنها بتدّي إحساس تغطية مش موجود.

⚠️ والتشغيلة التجريبية (`--no-alert`) مابتحفظش الحالة: من غير كده
تجربة واحدة بتسجّل العطل كأنه «اتبلّغ عنه»، والتنبيه الحقيقي
مايطلعش أبداً.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import monitor  # noqa: E402


def _state_at(tmp_path, monkeypatch, data=None):
    f = tmp_path / 'state.json'
    if data is not None:
        f.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(monitor, 'STATE_FILE', str(f))
    return f


def test_missing_state_file_starts_empty(tmp_path, monkeypatch):
    _state_at(tmp_path, monkeypatch)
    assert monitor._load_state() == {}


def test_corrupt_state_file_does_not_crash(tmp_path, monkeypatch):
    f = _state_at(tmp_path, monkeypatch)
    f.write_text('{ مش JSON', encoding='utf-8')
    assert monitor._load_state() == {}


def test_state_round_trip(tmp_path, monkeypatch):
    _state_at(tmp_path, monkeypatch)
    monitor._save_state({'checks': {'الواتساب': False}})
    assert monitor._load_state()['checks']['الواتساب'] is False


def test_save_is_atomic_no_tmp_left(tmp_path, monkeypatch):
    f = _state_at(tmp_path, monkeypatch)
    monitor._save_state({'checks': {}})
    assert not os.path.exists(str(f) + '.tmp'), 'ملف مؤقت اتساب ورا'


# ── الفحوص نفسها ──

class _Res:
    def __init__(self, data=None, count=None):
        self.data, self.count = data, count


class _Q:
    def __init__(self, res):
        self._res = res

    def select(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def gte(self, *a, **k):
        return self

    def execute(self):
        return self._res


class _DB:
    def __init__(self, rows):
        self._rows = rows

    def table(self, name):
        return _Q(_Res(data=self._rows.get(name, [])))


def test_whatsapp_check_fails_when_no_account():
    ok, detail = monitor.check_whatsapp_link(_DB({'wa_accounts': []}))
    assert ok is False and 'مربوط' in detail


def test_whatsapp_check_fails_when_all_disconnected():
    db = _DB({'wa_accounts': [{'id': '1', 'status': 'disconnected'}]})
    ok, detail = monitor.check_whatsapp_link(db)
    assert ok is False and 'disconnected' in detail


def test_whatsapp_check_passes_when_connected():
    db = _DB({'wa_accounts': [{'id': '1', 'status': 'connected'}]})
    ok, _ = monitor.check_whatsapp_link(db)
    assert ok is True


def test_bot_activity_flags_long_silence(monkeypatch):
    monkeypatch.setattr(monitor, 'MAX_QUIET_HOURS', 12)
    db = _DB({'bot_messages': [{'created_at': '2020-01-01T00:00:00'}]})
    ok, detail = monitor.check_bot_activity(db)
    assert ok is False and 'ساعة' in detail


def test_bot_activity_ok_on_fresh_install():
    """تركيب جديد من غير رسايل مش عطل."""
    ok, _ = monitor.check_bot_activity(_DB({'bot_messages': []}))
    assert ok is True


def test_bot_activity_ok_when_recent(monkeypatch):
    from datetime import timedelta
    recent = (monitor._now() - timedelta(hours=1)).isoformat()[:19]
    db = _DB({'bot_messages': [{'created_at': recent}]})
    ok, _ = monitor.check_bot_activity(db)
    assert ok is True


def test_alerts_are_sent_blocking():
    """التنبيه لازم يتبعت blocking — السكربت بيقفل بسرعة.

    ⚠️ `alerting.send` الافتراضي بيبعت في خيط `daemon=True`. ده
    صح جوه سيرفر شغّال، وغلط قاتل في سكربت بيقفل بعد ثانية:
    بايثون بيقتل خيوط الـdaemon على طول، فالمراقب يكتشف العطل
    ومايبلّغش عنه.
    """
    import inspect
    src = inspect.getsource(monitor.run)
    sends = src.count('alerting.send(')
    blocking = src.count('blocking=True')
    assert sends > 0, 'مفيش أي نداء لـalerting.send'
    assert blocking >= sends, (
        'فيه %d نداء تنبيه و%d منهم بس blocking=True' % (sends, blocking))
