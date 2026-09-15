"""
الإنذارات اللي بتوصل ديسكورد لازم تبقى أعطال حقيقية.

١٥ سبتمبر ٢٠٢٦ — قناة #alerts كان فيها إنذارين كدابين:

  • «فشلت النسخة الاحتياطية — نسخة قاعدة البيانات طلعت فاضية» (١٢ سبتمبر)
    النسخ كلها كانت سليمة في اللوج. النص ده **بالحرف** هو اللي بيبعته
    `test_backup_alert.py` — والسكربت الحقيقي بيضيف الحجم «(N بايت)».
    يعني `pytest` اتشغّل على جهاز فيه `ALERT_WEBHOOK` في `.env`، و
    `load_dotenv()` في conftest حمّله، فالاختبار بعت إنذار حقيقي.
  • «الواجهة وقعت عند موظف» من **bingbot** على /agent — زاحف مش موظف.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_probe_inner_alert_is_blocked():
    """بيتشغّل من الاختبار اللي تحته في عملية منفصلة بـALERT_WEBHOOK حقيقي الشكل."""
    import pytest
    if not os.getenv('ALERT_ISOLATION_PROBE'):
        pytest.skip('بيتشغّل من test_test_suite_never_sends_real_alerts بس')
    import alerting
    assert alerting.send('probe', 'x', key='probe-isolation') is False


def test_test_suite_never_sends_real_alerts():
    """حتى لو `.env` أو البيئة فيها رابط ديسكورد، الاختبارات مابتبعتش عليه."""
    env = dict(os.environ, ALERT_ISOLATION_PROBE='1',
               ALERT_WEBHOOK='https://discord.com/api/webhooks/0/should-not-be-used')
    r = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
         'tests/test_alerts_isolation.py::test_probe_inner_alert_is_blocked'],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0 and 'skipped' not in r.stdout, r.stdout[-1500:] + r.stderr[-800:]


def _clientlog(client, ua):
    import json
    return client.post('/api/_clientlog', data=json.dumps({
        'kind': 'error', 'message': 'Uncaught ReferenceError: $ is not defined',
        'source': 'https://al-saeb-crm.online/static/js/app/03-leaderboard.js?v=1',
        'line': 15, 'page': '/agent', 'ua': ua}),
        headers={'Content-Type': 'application/json', 'User-Agent': ua})


def test_crawler_errors_are_logged_but_not_alerted(client, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    import alerting
    sent = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: sent.append(a) or True)
    bing = ('Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; '
            'bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/136.0.0.0 Safari/537.36')
    assert _clientlog(client, bing).status_code == 204
    assert sent == []
    assert 'bingbot' in (tmp_path / 'clienterr.log').read_text(encoding='utf-8'), 'لازم يتسجّل برضه'


def test_employee_errors_still_alert(client, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    import alerting
    sent = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: sent.append(a) or True)
    chrome = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36')
    assert _clientlog(client, chrome).status_code == 204
    assert len(sent) == 1
