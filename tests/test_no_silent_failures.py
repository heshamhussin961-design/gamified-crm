"""
مفيش عطل يفضل صامت.

⚠️ **الدرس اللي اتدفع تمنه:**
النظام ده كان فيه **٨ أعطال حقيقية** مستخبية شهور — كلها بنفس النمط:
الكود بيمسك الاستثناء، بيكمّل، **ومحدش يعرف أبداً**.

  • التصعيد كان بيفشل كل ساعة — ماشتغلش ولا مرة من ساعة ما اتنشر
  • كرون followup-sweep و auto-checkout محجوبين — بيفشلوا في صمت
  • بوابة الواتساب مش شغّالة — الحساب بيتعمل و«جاري الربط» للأبد
  • مفتاح OpenAI بيتكتب في اللوج كل ليلة

الفرق اللي الملف ده بيحرسه:

    مكتوم + مسجّل  ✅  النظام يكمل، وإنت تعرف
    مكتوم + صامت   ❌  النظام يكمل، ومحدش يعرف أبداً

**مش المطلوب نشيل كل `except`.** فيه حالات الكتم فيها صح — فشل
إشعار مايصحّش يوقّف تسجيل ليد. المطلوب إن كل كتم **يسيب أثر**.
"""

import ast
import glob
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_FILES = ['app.py', 'core.py', 'escalation.py', 'bot_agents.py', 'outreach.py',
          'lead_watchdog.py', 'sales_targets.py', 'agent_brain.py',
          'ml_scoring.py', 'wa_gateway.py', 'ai_client.py',
          'whatsapp_client.py', 'storage_local.py', 'firebase_client.py']

# قيم بترجّع «مفيش حاجة» — أخطر شكل، لأن المنادي بيفتكرها نتيجة
# صحيحة مش فشل
_EMPTY = {'None', '[]', '{}', '0', 'False', '""', "''", '-1'}


def _handlers():
    for rel in _FILES + sorted(glob.glob(os.path.join(ROOT, 'modules', '*.py'))):
        path = rel if os.path.isabs(rel) else os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        src = open(path, encoding='utf-8').read()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.ExceptHandler):
                yield os.path.basename(path), node


def _is_logged(node):
    body = ast.unparse(node)
    return 'logger.' in body or 'log(' in body


def test_no_handler_returns_empty_without_logging():
    """
    ⚠️ أخطر نمط: `except: return None` أو `return []`.
    المنادي بيفتكر «مفيش بيانات» وهي في الحقيقة **فشل**، فالنظام
    بيمشي على معلومة غلط من غير أي إنذار.
    """
    bad = []
    for fname, node in _handlers():
        if _is_logged(node):
            continue
        if len(node.body) == 1 and isinstance(node.body[0], ast.Return):
            v = node.body[0].value
            code = ast.unparse(v) if v else 'None'
            if code in _EMPTY:
                bad.append(f'{fname}:{node.lineno} → return {code}')
    assert not bad, (
        'معالجات بترجّع فاضي من غير تسجيل:\n  ' + '\n  '.join(bad))


def test_no_bare_pass_handler():
    """
    `except Exception: pass` = العطل بيتمسح من الوجود.
    لو محتاج تكتم، اكتم **وسجّل**.
    """
    bad = []
    for fname, node in _handlers():
        if _is_logged(node):
            continue
        if len(node.body) == 1 and isinstance(node.body[0], (ast.Pass,
                                                             ast.Continue)):
            bad.append(f'{fname}:{node.lineno}')
    assert not bad, (
        'معالجات صامتة تماماً (pass/continue):\n  ' + '\n  '.join(bad))


def test_quiet_helper_exists_and_logs():
    """
    `quiet()` هو البديل المعتمد لـ`contextlib.suppress` — بيكتم
    **ويسجّل**. لو اتشال أو بطّل يسجّل، النمط الصامت بيرجع تاني.
    """
    import logging

    from core import quiet

    records = []

    class Grab(logging.Handler):
        def emit(self, r):
            records.append(r.getMessage())

    lg = logging.getLogger('alsaeb')
    h = Grab()
    lg.addHandler(h)
    try:
        with quiet('اختبار'):
            raise ValueError('عطل تجريبي')
    finally:
        lg.removeHandler(h)

    assert records, 'quiet() كتم العطل من غير ما يسجّله'
    assert 'اختبار' in records[0]
    assert 'عطل تجريبي' in records[0]


def test_quiet_never_swallows_shutdown_signals():
    """
    KeyboardInterrupt و SystemExit إشارات إيقاف مش أعطال. كتمهم
    بيخلّي الخدمة ماتردّش على Ctrl+C ولا على إيقاف دوكر.
    """
    from core import quiet
    for sig in (KeyboardInterrupt, SystemExit):
        try:
            with quiet('x'):
                raise sig()
        except sig:
            continue
        raise AssertionError(f'{sig.__name__} اتكتمت — ممنوع')
