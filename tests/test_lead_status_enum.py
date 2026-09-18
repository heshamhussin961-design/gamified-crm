"""
كل حالة ليد الواجهة بتبعتها لازم تكون موجودة في الـenum.

⚠️ «لم يرد» و«ساخن» كانوا في الواجهة من زمان، ومتضافين بالإيد على
سيرفر الصائب بس. أي نسخة جديدة كانت بتقع بـ500 أول ما حد يضغط
الفلتر. اتكشف على نسخة عميل يوم ١٨ سبتمبر ٢٠٢٦.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _enum_values():
    schema = (ROOT / 'schema_local.sql').read_text(encoding='utf-8')
    m = re.search(r"CREATE TYPE lead_status AS ENUM \(([^)]+)\)", schema)
    assert m, 'تعريف lead_status مش موجود في schema_local.sql'
    return {v.strip().strip("'") for v in m.group(1).split(',')}


def test_ui_statuses_exist_in_the_schema():
    # الحالات اللي الواجهة بتفلتر بيها فعلاً (زرايرها في admin.html)
    needed = {'new', 'contacted', 'interested', 'meeting_set', 'negotiation',
              'closed_won', 'closed_lost', 'rejected', 'no_answer', 'hot'}
    missing = needed - _enum_values()
    assert not missing, f'حالات في الواجهة مش في الـenum: {missing}'


def test_a_migration_adds_the_two_late_statuses():
    """النسخة الجديدة لازم تاخدهم من ترحيل، مش من تعديل يدوي على السيرفر."""
    sqls = ' '.join(p.read_text(encoding='utf-8') for p in (ROOT / 'migrations').glob('*.sql'))
    assert "ADD VALUE IF NOT EXISTS 'no_answer'" in sqls
    assert "ADD VALUE IF NOT EXISTS 'hot'" in sqls
