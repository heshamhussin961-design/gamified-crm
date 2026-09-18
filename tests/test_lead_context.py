"""
الوكيل بيجمع كلامه بنفسه — مابيستناش حد يكتبله.

⚠️ العطل اللي بتحرسه الاختبارات دي
──────────────────────────────────
الكلام المتاح عن العملاء متفرّق على أربع جداول. المقاس على
الإنتاج يوم ١٠ سبتمبر ٢٠٢٦:

    bot_messages       241 صف
    lead_notes         304 صف
    wa_messages        194 صف
    whatsapp_messages  152 صف
    ──────────────────────────
    الإجمالي           891 صف

وكان بيحصل إيه:

  • شاشة التحليل بتقرا `whatsapp_messages` **بس** — ١٧٪.
  • ولحظة التحويل بتبعت `[]` — صفر.

يعني الوكيل بيدّي المندوب سكور وتوصية وهو ماشافش المحادثة اللي
العميل عملها مع البوت أصلاً. وده بيفسّر ليه تحسين البرومبت لوحده
وصل لسقف: المشكلة مكانتش في السؤال، كانت في إن الإجابة اتاخدت من
غير بيانات.
"""
import ai_client
from tests._server_src import server_src  # noqa: E402


def test_gathers_from_all_four_sources():
    import inspect
    src = inspect.getsource(ai_client.gather_lead_context)
    for t in ('whatsapp_messages', 'lead_notes', 'bot_messages', 'wa_messages'):
        assert t in src, 'مصدر %s مش بيتجمّع — الوكيل بيحلّل ناقص' % t


def test_handoff_no_longer_analyses_blind():
    """⚠️ أهم لحظة في رحلة العميل كانت بتتحلّل بصفر رسايل."""
    with open('modules/messaging.py', encoding='utf-8') as fh:
        src = fh.read()
    assert 'gather_lead_context(db, lead.data[0])' in src, \
        'التحويل لسه بيحلّل من غير محادثة'
    assert "ai_client.analyze_lead(\n                    lead.data[0]," in src, \
        'لسه بيبعت قاموس مقصوص بدل صف الليد كامل'


def test_screen_reads_more_than_one_table():
    src = server_src()
    assert 'ai_client.gather_lead_context(db, lead.data)' in src, \
        'شاشة التحليل لسه بتقرا جدول واحد'


def test_partial_failure_still_returns_what_it_has(monkeypatch):
    """
    ⚠️ مصدر واقع **مايوقفش** الباقي: تحليل بـ٣ مصادر أحسن بكتير
    من تحليل بصفر. الفشل بيتسجّل مابيتبلعش.
    """
    class Boom:
        def table(self, name):
            raise RuntimeError('الجدول ده واقع')

    out = ai_client.gather_lead_context(Boom(), {'id': 'L1', 'phone': '2010'})
    assert out == [], 'المفروض يرجّع قايمة فاضية مش يرمي استثناء'


def test_messages_are_ordered_in_time(monkeypatch):
    """الترتيب الزمني مهم — «مش مهتم» في الآخر غير «مش مهتم» في الأول."""
    import inspect
    src = inspect.getsource(ai_client.gather_lead_context)
    assert 'out.sort(' in src and 'created_at' in src
