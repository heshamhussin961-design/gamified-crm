"""
توجيه عميل قاعدة البيانات — `db` للبيانات، `supabase` للمصادقة بس.

⚠️ **بق حقيقي اتكشف من لوج الإنتاج:**
`modules/messaging.py` كان بيمرّر `supabase` (عميل المصادقة السحابي)
لدوال البيانات — التصعيد والمتابعة والبوتات والاستيراد. النتيجة إنهم
كانوا بيدوّروا على الجداول في **Supabase السحابي** بدل قاعدة البيانات
المحلية، والخطأ كان بيطلع كل ساعة:

    PGRST205: Could not find the table 'public.lead_handoffs'

ميزة التصعيد كلها ماشتغلتش ولا مرة في وضع القاعدتين، والخطأ كان
بيتسجّل في اللوج وماحدش بيقراه.

القاعدة في CLAUDE.md: **`db.table()` للبيانات · `supabase.auth.*`
للمصادقة**. مفيش استثناء.
"""

import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# دوال بتشتغل على البيانات — أول باراميتر لازم يكون `db`
_DATA_FUNCS = {
    'run_escalations', 'send_first_notification', 'send_next_pending',
    'acknowledge', 'create_handoff', 'run_followups',
    'run_bulk_outreach', 'handle_incoming_message', 'insert_with_client',
}


def _calls_with_wrong_client(path):
    """كل نداء لدالة بيانات ماشي لها `supabase` كأول باراميتر."""
    tree = ast.parse(open(path, encoding='utf-8').read())
    bad = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, 'id', None)
        if name not in _DATA_FUNCS:
            continue
        first = node.args[0]
        if isinstance(first, ast.Name) and first.id == 'supabase':
            bad.append(f'{os.path.basename(path)}:{node.lineno} → {name}(supabase, …)')
    return bad


def test_data_functions_never_receive_the_auth_client():
    """
    لو الاختبار ده وقع: غيّر `supabase` لـ`db` في النداء.
    `supabase` للمصادقة بس — الجداول مش موجودة فيه.
    """
    bad = []
    for rel in ('app.py', 'modules/messaging.py', 'modules/gamification.py',
                'modules/offers.py', 'modules/accounting.py',
                'modules/agent_chat.py'):
        path = os.path.join(ROOT, rel)
        if os.path.exists(path):
            bad += _calls_with_wrong_client(path)
    assert not bad, 'دوال بيانات بتاخد عميل المصادقة:\n  ' + '\n  '.join(bad)


def test_the_checker_actually_catches_it(tmp_path):
    """
    اختبار حراسة بيعدّي على الفاضي أخطر من مفيش اختبار — نتأكد إنه
    بيمسك النمط ده فعلاً.
    """
    f = tmp_path / 'sample.py'
    f.write_text('run_escalations(supabase, send)\n', encoding='utf-8')
    assert _calls_with_wrong_client(str(f))

    f.write_text('run_escalations(db, send)\n', encoding='utf-8')
    assert not _calls_with_wrong_client(str(f))
