"""
أرقام الداشبورد لازم توافق شاشة الليدز.

**اللي حصل:** الداشبورد قال «إجمالي الليدز ١٠,٤٨٠» وشاشة الليدز
قالت ٦٩٨ في نفس اللحظة. الرقمين مأخوذين من مصدرين بفلترين مختلفين.

الأخطر مش الاختلاف — الأخطر **معدل التحويل**: صفقة واحدة من ٧٠٠
= ٠.١٪، ومن ١٠,٤٨٠ = ٠.٠١٪. المقام الغلط بيخلّي فريق شغّال يبان
كأنه واقف، والقرار اللي بيتاخد على الرقم ده بيبقى على حد.
"""

import ast
import re


def _fn(name, path='app.py'):
    src = open(path, encoding='utf-8').read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.unparse(node)
    return None


def _pipeline_sql():
    src = open('schema_local.sql', encoding='utf-8').read()
    i = src.index('CREATE OR REPLACE FUNCTION get_pipeline_stats()')
    return src[i:i + 700]


def test_pipeline_excludes_the_archive():
    """
    ⚠️ الأرشيف ٩,٧٥٤ ليد محدش شغّال عليهم. عدّهم في المسار بيغرق
    شغل الفريق الحقيقي (٦٩٨) في رقم مالوش معنى تشغيلي.
    """
    sql = _pipeline_sql()
    assert 'assigned_to IS NOT NULL' in sql, 'المسار لسه بيعدّ الأرشيف'


def test_pipeline_excludes_merged_and_archived_copies():
    """
    ⚠️ الـ٢٨ نسخة اللي اندمجت بقت `is_active = false` — لسه في
    الجدول عشان القرار يبقى قابل للرجوع. عدّها في المسار بيخلّي
    الرقم أكبر من الحقيقة.
    """
    assert 'is_active' in _pipeline_sql(), 'المعطّل لسه بيتعدّ'


def test_the_archive_count_is_still_available():
    """
    الرقم مابيتشالش — بيتنقل لمكانه. `get_pool_count()` بتخلّيه
    ينعرض جنب رقم المسار بدل ما يختفي خالص.
    """
    src = open('schema_local.sql', encoding='utf-8').read()
    assert 'get_pool_count' in src
    i = src.index('CREATE OR REPLACE FUNCTION get_pool_count')
    assert 'assigned_to IS NULL' in src[i:i + 300]


def test_campaign_rate_uses_the_same_filter():
    """
    ⚠️ نسبة نجاح الحملة كانت بتتحسب على **كل** ليدز المشروع، بما
    فيهم اللي في الأرشيف. حملة جابت ١٠٠ ليد، ٥٠ اتوزّعوا و٢ قفلوا:
    النسبة الحقيقية ٤٪، والقديمة كانت بتقول ٢٪ — ونص الفرق ده
    ليدز محدش فتحها أصلاً.
    """
    body = _fn('admin_stats_advanced') or ''
    assert body, 'اسم دالة الداشبورد اتغيّر — شوف /api/admin/dashboard/stats'
    # ⚠️ التثبيت على `'closed_won'` لوحدها بيقع على `funnel_order`
    # اللي فوق في نفس الدالة. الفحص هنا على بلوك الحملات نفسه.
    i = body.index('campaign_stats.append')
    j = body.index('for c in ', 0, i)
    block = body[j:i]
    assert block.count("not_.is_('assigned_to', 'null')") >= 2, \
        'نسبة الحملة لسه بتتحسب على الأرشيف'
    assert block.count("eq('is_active', True)") >= 2, \
        'الحملات لسه بتعدّ النسخ المدموجة'


def test_the_migration_reports_both_numbers():
    """
    الهجرة لازم تطبع الرقمين — عشان اللي بيشغّلها يشوف إن الأرشيف
    اتنقل مكان مش اتمسح.
    """
    m = open('migrations/2026_08_07_pipeline_stats_assigned_only.sql',
             encoding='utf-8').read()
    assert 'الأرشيف' in m and 'RAISE NOTICE' in m
    assert re.search(r'get_pool_count', m)
