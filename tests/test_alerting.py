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
    with open('app.py', encoding='utf-8') as fh:
        src = fh.read()
    import re
    m = re.search(r'def backup_alert\(\):(.*?)\n@app\.route', src, re.S)
    assert m, 'مالقيناش مسار إنذار النسخة'
    assert 'alerting.send' in m.group(1), \
        'فشل النسخة الاحتياطية مش بيطلع برّه النظام'
