"""
قناة الإنذار اللي بتطلع برّه النظام.

المشكلة اللي بتحلها
───────────────────
كل إنذارات النظام كانت **جوّه التطبيق** — إشعار في `activity_feed`
أو push. ودي بتفشل في الحالتين اللي محتاجينها فيهم بالظبط:

  • لو التطبيق واقع، الإنذار مايتبعتش أصلاً.
  • ولو اتبعت، محتاج حد يفتح البرنامج عشان يشوفه.

يوم ٨-٩ سبتمبر ماتوا ٣١٧ زرار، والطريقة الوحيدة اللي اتكشف بيها
العطل إن حد فتح البرنامج ولقاه واقف — بعد يوم كامل.

⚠️ الاختبارات دي بتحرس حاجة دقيقة: **قناة الإنذار نفسها مايصحّش
تكسر النظام ولا تسكت في صمت.** قناة بتفشل من غير ما تقول أوحش من
مفيش قناة — انت فاكر نفسك مغطّى.
"""
import pytest

import alerting
from tests._server_src import server_src  # noqa: E402


@pytest.fixture(autouse=True)
def _clean():
    """كل اختبار يبدأ بكتم فاضي — وإلا الترتيب بيغيّر النتيجة."""
    alerting._last_sent.clear()
    yield
    alerting._last_sent.clear()


# ═══════════ من غير إعداد: سكوت مش كسر ═══════════

def test_silent_when_no_webhook_configured(monkeypatch):
    """
    ⚠️ إضافة قناة إنذار مايصحّش تبقى **شرط** لتشغيل النظام.
    من غير المتغيّر، الدالة بترجّع False وبس.
    """
    monkeypatch.delenv('ALERT_WEBHOOK', raising=False)
    assert alerting.send('حاجة وقعت') is False


def test_empty_webhook_is_treated_as_absent(monkeypatch):
    monkeypatch.setenv('ALERT_WEBHOOK', '   ')
    assert alerting.send('حاجة وقعت') is False


# ═══════════ الإرسال ═══════════

def test_sends_when_configured(monkeypatch):
    sent = []
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', lambda u, p: sent.append((u, p)) or 200)
    assert alerting.send('النسخة فشلت', 'التفاصيل', blocking=True) is True
    assert sent, 'مفيش أي إرسال'
    body = str(sent[0][1])
    assert 'النسخة فشلت' in body
    assert 'التفاصيل' in body


@pytest.mark.parametrize('url,field', [
    ('https://hooks.slack.com/services/x', 'text'),
    ('https://discord.com/api/webhooks/x', 'content'),
    ('https://api.telegram.org/bot1/sendMessage?chat_id=2', 'text'),
])
def test_payload_shape_follows_the_url(monkeypatch, url, field):
    """
    الشكل بيتحدد من الرابط — من غير أي إعداد زيادة. ديسكورد بياخد
    `content` وسلاك بياخد `text`؛ الغلط هنا معناه إن الرسالة بتتبعت
    وبترجع 400 ومحدش يشوفها.
    """
    sent = []
    monkeypatch.setenv('ALERT_WEBHOOK', url)
    monkeypatch.setattr(alerting, '_post', lambda u, p: sent.append(p) or 200)
    alerting.send('عنوان', blocking=True)
    assert field in sent[0], 'الحمولة مش بالشكل اللي %s بيفهمه' % url


# ═══════════ كتم التكرار ═══════════

def test_repeat_within_the_mute_window_is_dropped(monkeypatch):
    """
    ⚠️ عطل بيتكرر كل دقيقة (كرون بيفشل، قاعدة واقعة) كان هيبعت مية
    رسالة في الساعة. واللي بيحصل ساعتها إن الواحد بيكتم القناة
    كلها — فالإنذار الجاي المهم مايوصلش.
    """
    sent = []
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', lambda u, p: sent.append(p) or 200)

    assert alerting.send('نفس العطل', key='k1', blocking=True) is True
    assert alerting.send('نفس العطل', key='k1', blocking=True) is False
    assert len(sent) == 1


def test_different_alerts_are_not_muted_by_each_other(monkeypatch):
    """الكتم لكل عطل لوحده — مش للقناة كلها."""
    sent = []
    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', lambda u, p: sent.append(p) or 200)

    assert alerting.send('عطل أ', key='a', blocking=True) is True
    assert alerting.send('عطل ب', key='b', blocking=True) is True
    assert len(sent) == 2


# ═══════════ الفشل بيتقال ═══════════

def test_a_failing_webhook_does_not_raise(monkeypatch):
    """
    ⚠️ الإنذار مايصحّش يكسر العملية اللي بعتته. لو الويبهوك واقع،
    النسخة الاحتياطية لازم تكمّل تبلّغ بالطرق التانية.
    """
    def boom(u, p):
        raise OSError('الشبكة واقعة')

    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', boom)
    alerting.send('عطل', blocking=True)   # مايرميش


def test_a_failing_webhook_is_logged(monkeypatch, caplog):
    """
    قناة إنذار بتفشل في صمت أوحش من مفيش قناة: انت فاكر نفسك مغطّى.
    """
    def boom(u, p):
        raise OSError('الشبكة واقعة')

    monkeypatch.setenv('ALERT_WEBHOOK', 'https://hooks.slack.com/services/x')
    monkeypatch.setattr(alerting, '_post', boom)
    with caplog.at_level('ERROR'):
        alerting.send('عطل', blocking=True)
    assert any('الإنذار' in r.message or 'الإنذار' in str(r.args)
               for r in caplog.records), 'فشل الإرسال مااتسجّلش'


# ═══════════ موصّل بفشل النسخة الاحتياطية ═══════════

def test_backup_failure_route_sends_an_external_alert():
    """
    ده المكان اللي البند كله اتعمل عشانه. لو حد شال السطر ده،
    فشل النسخة بيرجع يوصل جوّه التطبيق بس.
    """
    src = server_src()
    import re
    m = re.search(r'def backup_alert\(\):(.*?)\n@(?:app|bp)\.route', src, re.S)
    assert m, 'مالقيناش مسار إنذار النسخة'
    assert 'alerting.send' in m.group(1), \
        'فشل النسخة الاحتياطية مش بيطلع برّه النظام'


# ═══════════ بيبعت على العطل الحقيقي — مش على ضجيج ═══════════
#
# ⚠️ الاختبارات دي بتحرس **التوازن**: قناة بتبعت على كل حاجة
# بتتكتم، وقناة مابتبعتش خالص مالهاش لازمة. الاتنين نفس النتيجة:
# العطل الحقيقي مايوصلش.

def _app_src():
    """
    مصدر السيرفر كله — `app.py` + الوحدات المفصولة.

    ⚠️ الاختبارات دي بتفتّش في **نص الكود** مش في السلوك، فأول ما
    دالة تتنقل لـ`modules/` الاختبار كان بيقول «مالقيناش المسار»
    وهو سليم تمامًا. بنقرا الاتنين عشان التقسيم مايكسرش الحراسة.
    """
    import glob
    out = []
    for path in ['app.py', 'core.py'] + sorted(glob.glob('modules/*.py')):
        with open(path, encoding='utf-8') as fh:
            out.append(fh.read())
    return chr(10).join(out)


@pytest.mark.parametrize('status', [400, 404, 500, 503])
def test_server_response_alerts_only_for_5xx(client, monkeypatch, status):
    import app
    import core
    sent = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: sent.append((a, k)))
    monkeypatch.setitem(app.app.view_functions, 'leads.admin_delete_lead',
                        lambda **_: core.error_response('test response', status))
    result = client.delete('/api/leads/L1', headers={'Authorization': 'Bearer test-token'})
    assert result.status_code == status
    assert len(sent) == (1 if status >= 500 else 0)


def test_server_alert_key_is_stable(client, monkeypatch):
    import app
    import core
    sent = []
    monkeypatch.setattr(alerting, 'send', lambda *a, **k: sent.append(k['key']))
    monkeypatch.setitem(app.app.view_functions, 'leads.admin_delete_lead',
                        lambda **_: core.error_response('test response', 500))
    for lead_id in ('L1', 'L2'):
        response = client.delete('/api/leads/' + lead_id,
                                 headers={'Authorization': 'Bearer test-token'})
        assert response.status_code == 500
    assert len(sent) == 2 and sent[0] == sent[1]


def test_frontend_crash_sends_an_alert():
    """
    ⚠️ أهم إشارة في النظام: الواجهة بتقع من غير **أي** أثر في
    السيرفر. ده بالظبط عطل ٨ سبتمبر — ٣١٧ زرار ميت وصفر لوج.
    """
    import re
    # ⚠️ الحد لازم يكون آخر الدالة مش أول `return` — الدالة فيها
    # `return ('', 429)` بدري لحد المعدّل، والقص عنده كان بيخلي
    # الاختبار يقع على كود سليم.
    m = re.search(r'def _client_error_log\(\):(.*?)(?:\n@(?:app|bp)\.route|\Z)',
                  _app_src(), re.S)
    assert m, 'مالقيناش مسار أخطاء الواجهة'
    assert 'alerting.send' in m.group(1), 'أعطال الواجهة مش بتوصل برّه'


def test_frontend_alert_key_strips_numbers():
    """
    نفس العطل على ليد ١٢٣ و٤٥٦ هو **نفس العطل**. من غير شيل
    الأرقام من البصمة، عطل واحد بيبعت مية رسالة.
    """
    assert "'N', _msg)" in _app_src(), \
        'بصمة خطأ الواجهة مش بتشيل الأرقام — ده هيكرر الرسايل'




# ═══════════ فشل تحميل مورد: نت العميل مش عطل النظام ═══════════
#
# ⚠️ حصل يوم ١٠ سبتمبر ٢٠٢٦: إنذار «SCRIPT فشل تحميل
# 05-ai-report.js». الفحص الفوري طلّع إن الملف موجود وبيرجّع 200،
# وصفر طلب فاشل عليه في اللوج، والإنذار جه بعد آخر نشر بـ٣٦ دقيقة.
#
# يعني الطلب ماوصلش السيرفر أصلاً — اتصال الموظف قطع.
#
# ولو ده بيبعت، كل موظف نته بيقطع بيولّد إنذار، والواحد بيكتم
# القناة — فالعطل الحقيقي مايوصلش. وده بالظبط اللي القناة اتبنت
# عشان تتجنّبه.

def _client_error_src():
    # ⚠️ الدالة اتنقلت لـ`modules/files.py` وبقت آخر حاجة في الملف،
    # فالنهاية ممكن تكون آخر الملف مش `@route` اللي بعدها.
    import re
    src = _app_src()
    m = re.search(r'def _client_error_log\(\):(.*?)(?:\n@(?:app|bp)\.route|\Z)',
                  src, re.S)
    assert m, 'مالقيناش مسار أخطاء الواجهة'
    return m.group(1)


def test_existing_asset_failure_does_not_alert():
    """الملف موجود = مشكلة عند العميل. لوج، مش إنذار."""
    body = _client_error_src()
    assert 'os.path.isfile' in body, \
        'مفيش فحص لوجود الملف — أي قطع نت هيبعت إنذار'
    # ⚠️ الشرط لازم يشوف `kind` مش النص العربي بس. أول تجربة على
    # الإنتاج وصلت «??? ????? SCRIPT» — الترميز اتكسر في الطريق
    # فالشرط النصي مامطبقش والإنذار اتبعت.
    assert "_d.get('kind') == 'resource'" in body, \
        'الفحص معتمد على نص عربي بس — أي كسر ترميز بيلغيه'
    assert '_skip = True' in body
    assert 'not _skip' in body, 'الفحص متعملش بس مش موصّل بالإرسال'


def test_missing_asset_still_alerts_loudly():
    """
    ⚠️ الفحص **مش إسكات**: ملف مش موجود = نشر مكسور، ودي نفس
    عيلة عطل ٨ سبتمبر — لازم يوصل، وبتنبيه أوضح.
    """
    body = _client_error_src()
    assert 'مش موجود على السيرفر' in body, \
        'ملف ناقص مش بيتميّز عن قطع النت — الاتنين هيبقوا نفس الرسالة'
