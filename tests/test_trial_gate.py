"""
فترة التجربة — العدّاد والقفل.

⚠️ القفل لازم يكون **في السيرفر**: شاشة في المتصفح بتتقفل بـF12.
والاستثناء لحساب الدعم لازم يفضل شغّال، وإلا القفل بيقفل علينا الباب
اللي هنمدّد منه.
"""
from datetime import datetime, timedelta, timezone

import trial_gate

NOW = datetime(2026, 9, 22, 9, 0, tzinfo=timezone.utc)
CFG = {
    'starts_at': '2026-09-20T20:00:00Z',
    'ends_at': '2026-09-25T10:00:00Z',
    'company': 'BARQ 360',
    'whatsapp': '+971581026759',
    'phone': '+971555377823',
    'bypass_emails': ['support@skykeys.barq360.ae'],
}


def _cfg(monkeypatch, cfg=CFG):
    monkeypatch.setattr(trial_gate, 'config', lambda: cfg)


def test_countdown_runs_between_start_and_end(monkeypatch):
    _cfg(monkeypatch)
    s = trial_gate.status(now=NOW)
    assert s['enabled'] and not s['expired'] and s['show_countdown']
    assert s['seconds_left'] == int((datetime(2026, 9, 25, 10, tzinfo=timezone.utc) - NOW).total_seconds())
    assert s['whatsapp'] == '+971581026759'


def test_countdown_hidden_before_it_starts(monkeypatch):
    """قبل يوم البداية مفيش عدّاد — مالوش لازمة يشغّل بال حد."""
    _cfg(monkeypatch)
    s = trial_gate.status(now=datetime(2026, 9, 18, 12, tzinfo=timezone.utc))
    assert s['enabled'] and not s['expired'] and not s['show_countdown']


def test_expired_after_the_deadline(monkeypatch):
    _cfg(monkeypatch)
    s = trial_gate.status(now=datetime(2026, 9, 25, 10, 0, 1, tzinfo=timezone.utc))
    assert s['expired'] and s['seconds_left'] == 0


def test_no_config_means_no_gate(monkeypatch):
    """أي نسخة تانية (الصائب) مالهاش إعداد تجربة — مايتقفلش عليها حاجة."""
    _cfg(monkeypatch, {})
    s = trial_gate.status(now=NOW)
    assert not s['enabled'] and not s['expired']


def test_broken_date_does_not_lock_the_system(monkeypatch):
    """⚠️ تاريخ مكتوب غلط مايقفلش النظام — القفل بالغلط أوحش من مفيش قفل."""
    _cfg(monkeypatch, {**CFG, 'ends_at': 'الجمعة الجاية'})
    s = trial_gate.status(now=NOW)
    assert not s['enabled'] and not s['expired']


def test_support_account_still_gets_in(monkeypatch):
    _cfg(monkeypatch)
    assert trial_gate.is_bypassed('Support@SkyKeys.Barq360.ae') is True
    assert trial_gate.is_bypassed('admin@skykeys.barq360.ae') is False
    assert trial_gate.is_bypassed(None) is False


def test_login_and_status_paths_stay_open():
    """بعد القفل لازم الدخول وشاشة التجربة يفضلوا شغّالين."""
    for path in ('/api/config', '/api/trial', '/api/health/deep', '/api/auth/login'):
        assert any(path.startswith(p) for p in trial_gate.OPEN_PREFIXES)
    for path in ('/api/leads', '/api/listings', '/api/me'):
        assert not any(path.startswith(p) for p in trial_gate.OPEN_PREFIXES)


def test_expired_api_call_is_blocked_with_contacts(client, monkeypatch):
    """النداء بعد القفل بيرجّع 402 ومعاه أرقام التواصل — الواجهة بتقرا منها."""
    _cfg(monkeypatch, {**CFG, 'ends_at': (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()})
    r = client.get('/api/leads')
    assert r.status_code == 402
    body = r.get_json()
    assert body['code'] == 'trial_expired'
    assert body['trial']['whatsapp'] == '+971581026759'


def test_running_trial_does_not_block(client, monkeypatch):
    _cfg(monkeypatch, {**CFG, 'ends_at': (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()})
    assert client.get('/api/leads').status_code != 402
