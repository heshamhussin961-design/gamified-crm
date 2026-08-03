"""
تنبيه فشل النسخة الاحتياطية.

⚠️ نسخة احتياطية بتفشل **في صمت** أخطر من مفيش نسخة خالص:
مفيش نسخة = إنت عارف إنك مكشوف. نسخة بتفشل من ورا ضهرك = إنت فاكر
نفسك متأمّن لحد اليوم اللي تحتاجها فيه.
"""

import os


def test_rejects_without_secret(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    assert client.post('/api/backup/alert',
                       json={'message': 'فشل'}).status_code == 403


def test_rejects_wrong_secret(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    res = client.post('/api/backup/alert', json={'message': 'فشل'},
                      headers={'X-Cron-Secret': 'wrong'})
    assert res.status_code == 403


def test_rejects_when_secret_not_configured(client, fake_supabase, monkeypatch):
    """مفيش سر = المسار مقفول، مش مفتوح للكل."""
    monkeypatch.delenv('CRON_SECRET', raising=False)
    res = client.post('/api/backup/alert', json={'message': 'فشل'},
                      headers={'X-Cron-Secret': ''})
    assert res.status_code == 403


def test_requires_a_message(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    res = client.post('/api/backup/alert', json={},
                      headers={'X-Cron-Secret': 's3cret'})
    assert res.status_code == 400


def test_accepts_and_notifies(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('CRON_SECRET', 's3cret')
    fake_supabase.set_table_default('employees', [{'id': 'owner-1'}])
    res = client.post('/api/backup/alert',
                      json={'message': 'نسخة قاعدة البيانات طلعت فاضية'},
                      headers={'X-Cron-Secret': 's3cret'})
    assert res.status_code == 200


def test_backup_script_exists_and_warns_when_local_only():
    """
    السكريبت لازم **يحذّر بصوت عالي** لو مفيش رفع خارجي — نسخة على
    نفس القرص اللي بتحمي منه مش نسخة احتياطية.
    """
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), 'scripts', 'backup.sh')
    assert os.path.exists(path), 'scripts/backup.sh مش موجود'
    src = open(path, encoding='utf-8').read()
    assert 'BACKUP_REMOTE' in src
    assert 'مابيحميش من عطل القرص' in src
    # ولازم يفحص إن الـdump مش فاضي
    assert '-lt 10000' in src


def test_cron_endpoints_are_csrf_exempt():
    """
    ⚠️ بق حقيقي اتكشف وأنا بضيف مسار النسخ الاحتياطي:
    `/api/leads/followup-sweep` و`/api/attendance/auto-checkout`
    بيتندهوا من الكرون بهيدر X-Cron-Secret **من غير Authorization**،
    وحارس الـCSRF كان بيرجّع 403 قبل ما المسار يشتغل — يعني الكرون
    بتاعهم بيفشل في صمت من غير ما حد يعرف.

    كلهم محميين بـCRON_SECRET جوّه، فالإعفاء مابيفتحش أي باب.
    """
    import app as app_module
    for path in ('/api/leads/followup-sweep',
                 '/api/attendance/auto-checkout',
                 '/api/backup/alert'):
        assert path in app_module.CSRF_EXEMPT_PATHS, path


def _script():
    import os
    return open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), 'scripts', 'backup.sh'),
        encoding='utf-8').read()


def test_backup_script_never_sources_dotenv():
    """
    ⚠️ حصل فعلاً: السكريبت كان بيعمل `. .env`، وباش حاول ينفّذ سطر
    مفتاح OpenAI كأنه أمر فطبع **المفتاح كله** في رسالة الخطأ —
    والكرون بيكتب ده في اللوج كل ليلة.

    القراءة لازم تكون بالاسم من غير تنفيذ.
    """
    src = _script()
    assert '. "$APP_DIR/.env"' not in src
    assert 'source' not in src.split('# التشغيل')[0]
    assert 'env_get()' in src


def test_uploads_are_not_backed_up_daily():
    """٥٢٥ ميجا × ١٤ يوم = ٧ جيجا من نسخ شبه متطابقة."""
    src = _script()
    assert 'BACKUP_UPLOADS_DAY' in src


def _healthcheck():
    import os
    return open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), 'scripts', 'healthcheck.sh'),
        encoding='utf-8').read()


def test_healthcheck_never_prints_secret_values():
    """
    ⚠️ ناتج سكريبت الفحص بيتنسخ ويتبعت. مفتاح واحد بيتسرّب كده
    بيفضل متسرّب — زي ما حصل مع مفتاح OpenAI في لوج النسخ الاحتياطي.

    فحص المفاتيح لازم يقول «موجود/ناقص» بس، من غير طباعة القيمة.
    """
    src = _healthcheck()
    # مفيش source لـ.env
    assert '. "$APP_DIR/.env"' not in src
    assert 'source' not in src
    # فحص الوجود بـgrep -q (مايطبعش) مش بقراءة القيمة
    assert 'grep -qE "^$1=.+"' in src


def test_healthcheck_is_read_only():
    """
    السكريبت لازم يبقى آمن يتشغّل في أي وقت. أي أمر بيغيّر حاجة
    بيخلّي حد يتردد قبل ما يفحص — وساعتها مابيفحصش.
    """
    src = _healthcheck()
    for dangerous in ('DELETE FROM', 'DROP ', 'UPDATE ', 'rm -rf',
                      'docker restart', 'docker stop'):
        assert dangerous not in src, dangerous


def test_healthcheck_verifies_protected_route_rejects():
    """
    فحص إن المسارات المحمية بترفض من غير توكن — لو رجعت 200 يبقى
    فيه تسريب بيانات وإحنا فاكرين النظام سليم.
    """
    assert '/api/leads' in _healthcheck()
