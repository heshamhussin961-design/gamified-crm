"""
شاشة «صحة النظام» — /admin/health و /api/admin/system-health.

الإنذار بيقول «فيه حاجة». الشاشة دي بتجاوب «النظام عامل إيه دلوقتي»:
آخر نسخة احتياطية، الواتساب متصل، البوت شغّال، وأعطال الموظفين الحقيقية
من غير ضجيج الزواحف والنتائج (شوف test_alerts_isolation.py).
"""
import json
from datetime import datetime, timedelta, timezone

H = {'Authorization': 'Bearer test-token'}


def _iso(delta):
    return (datetime.now(timezone.utc) - delta).isoformat().replace('+00:00', 'Z')


def test_page_renders(client):
    res = client.get('/admin/health')
    assert res.status_code == 200
    assert 'صحة النظام' in res.get_data(as_text=True)
    # صفحة تحت /admin/ = CSP صارمة: مفيش سكربت inline
    assert '<script>' not in res.get_data(as_text=True)


def test_api_is_admin_only(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent', 'id': 'test-user-id'})
    assert client.get('/api/admin/system-health', headers=H).status_code == 403


def test_api_reads_real_signals_and_filters_noise(client, admin_supabase, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    (tmp_path / '_system').mkdir()
    (tmp_path / '_system' / 'backup_status.json').write_text(json.dumps(
        {'at': _iso(timedelta(hours=3)), 'ok': True, 'db_bytes': 4_500_000,
         'remote': True, 'copies': 15}), encoding='utf-8')
    (tmp_path / '_system' / 'alerts.jsonl').write_text(
        json.dumps({'at': _iso(timedelta(hours=1)), 'title': 'الصفحة وقفت', 'body': 'x'},
                   ensure_ascii=False) + '\n', encoding='utf-8')
    chrome = 'Mozilla/5.0 (Windows NT 10.0) Chrome/152'
    lines = [
        {'kind': 'page-dead', 'message': 'ملف أساسي', 'source': 'a/01.js', 'ua': chrome},
        {'kind': 'error', 'message': '$ is not defined', 'cascade': True, 'ua': chrome},
        {'kind': 'error', 'message': '$ is not defined', 'ua': 'bingbot/2.0'},
        {'kind': 'push-register', 'stage': 'saved'},
        {'kind': 'error', 'message': 'boom', 'source': 'b.js', 'ua': chrome},
    ]
    (tmp_path / 'clienterr.log').write_text('\n'.join(
        '2026-09-15 10:00:00 | omar | ' + json.dumps(dict(d, at=_iso(timedelta(minutes=5))),
                                                    ensure_ascii=False)
        for d in lines) + '\n', encoding='utf-8')

    res = client.get('/api/admin/system-health', headers=H)
    assert res.status_code == 200, res.get_data(as_text=True)
    d = res.get_json()['data']
    assert d['backup']['known'] and d['backup']['ok'] and not d['backup']['stale']
    assert d['alerts']['last_24h'] == 1
    ce = d['client_errors']
    assert ce['page_dead'] == 1 and ce['errors'] == 1, ce   # cascade + bot + push مش محسوبين
    assert ce['recent'][0]['who'] == 'omar'


def test_stale_backup_is_flagged(client, admin_supabase, monkeypatch, tmp_path):
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    (tmp_path / '_system').mkdir()
    (tmp_path / '_system' / 'backup_status.json').write_text(json.dumps(
        {'at': _iso(timedelta(hours=40)), 'ok': True, 'db_bytes': 1}), encoding='utf-8')
    d = client.get('/api/admin/system-health', headers=H).get_json()['data']
    assert d['backup']['stale'] is True


def test_alerting_records_what_it_sends(monkeypatch, tmp_path):
    import alerting
    monkeypatch.setenv('FILE_STORAGE_PATH', str(tmp_path))
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', lambda url, payload: 200)
    assert alerting.send('عنوان', 'تفاصيل', key='rec-test', blocking=True)
    rec = (tmp_path / '_system' / 'alerts.jsonl').read_text(encoding='utf-8')
    assert 'عنوان' in rec
