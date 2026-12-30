"""
قناة إنذار واحدة تطلع **برّه** النظام.

⚠️ المشكلة اللي بتحلها
──────────────────────
كل الإنذارات في النظام كانت **جوّه التطبيق نفسه** — إشعار في
`activity_feed` أو push للموبايل. ودي بتفشل في الحالتين اللي
محتاجينها فيهم بالظبط:

  • لو التطبيق هو اللي واقع، الإنذار مايتبعتش أصلاً.
  • ولو اتبعت، محتاج حد يفتح البرنامج عشان يشوفه.

يوم ٨-٩ سبتمبر ماتوا ٣١٧ زرار في لوحة الأدمن، والطريقة الوحيدة
اللي اتكشف بيها العطل إن **حد فتح البرنامج ولقاه واقف** — بعد يوم
كامل. مفيش لوج قال، ومفيش إنذار وصل.

الوحدة دي بتبعت لرابط واحد برّه النظام. رسالة على تليفونك مش
إشعار في برنامج واقف.

الإعداد
───────
سطر واحد في `.env`:

    ALERT_WEBHOOK=https://hooks.slack.com/services/...
    ALERT_WEBHOOK=https://discord.com/api/webhooks/...
    ALERT_WEBHOOK=https://api.telegram.org/bot<TOKEN>/sendMessage?chat_id=<ID>

الشكل بيتحدد **من الرابط نفسه** — مفيش إعداد تاني.

⚠️ من غير المتغيّر ده الوحدة **بتسكت تمامًا** ومابتكسرش حاجة.
النظام بيفضل شغّال زي ما هو، بس من غير إنذار — وده مقصود: إضافة
قناة إنذار مايصحّش تبقى شرط لتشغيل النظام.
"""
import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request

from core import logger

# مهلة قصيرة عن قصد: الإنذار مايستاهلش يعطّل الطلب اللي بعته.
_TIMEOUT = 8

# ⚠️ كتم التكرار. عطل بيتكرر كل دقيقة (كرون بيفشل، قاعدة واقعة)
# كان هيبعت مية رسالة في الساعة — واللي بيحصل ساعتها إن الواحد
# بيكتم القناة كلها، فالإنذار الجاي المهم مايوصلش.
#
# نفس المفتاح مابيتبعتش تاني قبل ٣٠ دقيقة.
_MUTE_SECONDS = 1800
_last_sent = {}
_lock = threading.Lock()


def _shape(url, title, body):
    """يبني الحمولة حسب نوع الرابط — من غير أي إعداد زيادة."""
    text = '🚨 %s\n%s' % (title, body) if body else '🚨 %s' % title

    if 'api.telegram.org' in url:
        # تليجرام بياخد الرسالة كـquery أو JSON. الرابط فيه chat_id
        # أصلاً، فبنبعت JSON عادي مع النص.
        return {'text': text}, 'json'
    if 'discord.com' in url or 'discordapp.com' in url:
        return {'content': text[:1900]}, 'json'
    # سلاك وأغلب الويبهوكس التانية بتفهم `text`
    return {'text': text}, 'json'


# ⚠️ **الـUser-Agent مش تفصيلة — من غيره ديسكورد بيرفض.**
#
# `urllib` بيبعت `Python-urllib/3.x` افتراضيًا، وديسكورد بيرد عليه
# **403 Forbidden** على طول. اتجرّب على الإنتاج (١٠ سبتمبر):
#
#     من غير User-Agent  →  403
#     مع  User-Agent     →  204
#
# سلاك وتليجرام مابيهتموش، بس ده بيخلي القناة تشتغل على التلاتة
# من غير أي إعداد إضافي — وده الغرض من الوحدة كلها.
_UA = 'AlSaebCRM-Alerts/1.0 (+https://al-saeb-crm.online)'


def _post(url, payload):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url, data=data, method='POST',
        headers={'Content-Type': 'application/json; charset=utf-8',
                 'User-Agent': _UA})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return resp.status


def _system_dir():
    base = os.getenv('FILE_STORAGE_PATH', '/app/uploads')
    return os.path.join(base, '_system') if os.path.isdir(base) else ''


def _record(title, body):
    """سجل محلي بالإنذارات اللي خرجت — شاشة «صحة النظام» بتقرا منه.

    ديسكورد بيعرض الرسايل وبس: مابيقولش كام إنذار في الأسبوع ولا بيتدمج
    مع حالة النسخ والواتساب. ومجلد الملفات مربوط على القرص فالسجل بيعيش
    بعد النشر. آخر ٥٠٠ سطر بس.
    """
    d = _system_dir()
    if not d:
        return
    try:
        import time
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, 'alerts.jsonl')
        line = json.dumps({'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                           'title': str(title)[:200], 'body': str(body)[:500]},
                          ensure_ascii=False)
        with _lock:
            lines = []
            if os.path.exists(path) and os.path.getsize(path) > 200_000:
                with open(path, encoding='utf-8') as f:
                    lines = f.readlines()[-400:]
                with open(path, 'w', encoding='utf-8') as f:
                    f.writelines(lines)
            with open(path, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
    except OSError as e:
        logger.warning('تعذّر تسجيل الإنذار محليًا: %s', e)


def send(title, body='', key=None, blocking=False):
    """يبعت إنذار برّه النظام.

    Args:
        title: سطر واحد واضح — ده اللي بيبان في الإشعار.
        body:  تفاصيل (اختياري).
        key:   مفتاح كتم التكرار. الافتراضي هو العنوان نفسه.
        blocking: `True` بس لو النظام بيقفل ومحتاج الرسالة تخرج
                  قبل ما يموت. الافتراضي خيط منفصل عشان الإنذار
                  مايأخّرش أي طلب.

    بيرجّع `True` لو اتبعت (أو اتجدول)، و`False` لو مفيش قناة أو
    اتكتم.
    """
    url = (os.getenv('ALERT_WEBHOOK') or '').strip()
    if not url:
        # مفيش قناة — ده وضع صالح، مش خطأ.
        return False

    k = key or title
    import time
    now = time.time()
    with _lock:
        last = _last_sent.get(k, 0)
        if now - last < _MUTE_SECONDS:
            logger.debug('إنذار مكتوم (اتبعت من %ds): %s', int(now - last), k)
            return False
        _last_sent[k] = now
        # تنضيف بسيط عشان القاموس مايكبرش بلا سقف
        if len(_last_sent) > 500:
            for kk, vv in list(_last_sent.items()):
                if now - vv > _MUTE_SECONDS:
                    _last_sent.pop(kk, None)

    _record(title, body)
    payload, _kind = _shape(url, title, body)

    def _run():
        try:
            _post(url, payload)
            logger.info('إنذار اتبعت: %s', title)
            return True
        except (urllib.error.URLError, OSError, ValueError) as e:
            # ⚠️ فشل الإنذار **بيتسجّل** ومابيتبلعش. قناة إنذار
            # بتفشل في صمت أوحش من مفيش قناة: انت فاكر نفسك مغطّى.
            logger.error('فشل إرسال الإنذار (%s): %s', title, e)
            return False

    if blocking:
        return _run()
    else:
        threading.Thread(target=_run, daemon=True).start()
    return True
