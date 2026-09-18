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
from tests._server_src import server_src  # noqa: E402


def _fn(name, path=None):
    src = server_src() if path is None else open(path, encoding='utf-8').read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.unparse(node)
    return None


def _pipeline_sql():
    """
    جسم `get_pipeline_stats` **لوحده**.

    ⚠️ أول نسخة أخدت ٧٠٠ حرف بعد اسم الدالة — والنافذة دخلت جوه
    `get_assigned_count` اللي تحتها وفيها `assigned_to`، فالاختبار
    وقع على دالة تانية. الحدّ هنا على `$$;` اللي بتقفل الدالة.
    """
    src = open('schema_local.sql', encoding='utf-8').read()
    i = src.index('CREATE OR REPLACE FUNCTION get_pipeline_stats()')
    body = src[i:]
    return body[:body.index('$$;', body.index('AS $$') + 5) + 3]


def test_the_dashboard_shows_everything():
    """
    القسمة اللي المالك طالبها بالنص:

        صفحة الليدز   → المسحوب بس   (شغل الفريق)
        أرشيف الليدز  → غير المسحوب  (المخزون)
        لوحة التحكم   → الكل         (حجم الشركة)

    ⚠️ أنا فلترت لوحة التحكم كمان في أول محاولة — وده خلط بين تلات
    أسئلة مختلفة. مش مفروض التلات شاشات يطلعوا نفس الرقم.
    """
    sql = _pipeline_sql()
    assert 'assigned_to' not in sql, 'لوحة التحكم بتفلتر المسحوب — المفروض تعرض الكل'


def test_merged_copies_are_still_excluded():
    """
    ⚠️ «الكل» مش معناها المكرر كمان. الـ٢٨ نسخة اللي اندمجت بقت
    `is_active = false` — لسه في الجدول عشان القرار يبقى قابل
    للرجوع. عدّها معناه إن اللوحة بتقول عملاء أكتر من الواقع.
    """
    assert 'is_active' in _pipeline_sql(), 'النسخ المدموجة بتتعدّ تاني'


def test_the_split_is_available_for_the_ui():
    """
    الرقم الكلي لوحده مش كفاية — الواجهة محتاجة تعرض «منهم كذا
    مسحوب وكذا في الأرشيف» تحته، وإلا الرقم مالوش سياق.
    """
    src = open('schema_local.sql', encoding='utf-8').read()
    for fn, cond in (('get_pool_count', 'assigned_to IS NULL'),
                     ('get_assigned_count', 'assigned_to IS NOT NULL')):
        assert fn in src, f'{fn} مش موجودة'
        i = src.index(f'CREATE OR REPLACE FUNCTION {fn}')
        assert cond in src[i:i + 300], f'{fn} بتفلتر غلط'


def test_the_leads_page_still_filters():
    """
    ⚠️ التراجع عن فلتر لوحة التحكم ماينفعش يشيل فلتر صفحة الليدز
    معاه — دول حاجتين مختلفين في ملفين مختلفين، وسهل يتلغوا مع بعض
    بالغلط.
    """
    import ast
    src = server_src()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef) and node.name == 'get_leads':
            assert "not_.is_('assigned_to', 'null')" in ast.unparse(node),                 'صفحة الليدز رجعت تعرض الأرشيف'
            return
    raise AssertionError('get_leads مش موجودة')


def test_the_migration_reports_both_numbers():
    """
    الهجرة لازم تطبع الرقمين — عشان اللي بيشغّلها يشوف إن الأرشيف
    اتنقل مكان مش اتمسح.
    """
    m = open('migrations/2026_08_07_pipeline_stats_all_leads.sql',
             encoding='utf-8').read()
    for word in ('لوحة التحكم', 'صفحة الليدز', 'الأرشيف'):
        assert word in m, f'الهجرة مش بتطبع: {word}'
    # ⚠️ وبتتأكد إن التلاتة بتجمع — لو مجمعوش يبقى فيه فلتر تالت
    # مخبّي في مكان محدش واخد باله منه.
    assert 'RAISE WARNING' in m and re.search(r'<>\s*assigned \+ pool', m)
