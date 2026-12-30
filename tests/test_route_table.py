"""
جدول المسارات مايتغيّرش من ورا ضهرنا.

⚠️ الاختبار ده اتكتب مخصوص عشان **تقسيم `app.py`**. الملف ١٣ ألف سطر
و٢٧١ مسار، وبينتقلوا لملفات منفصلة على مراحل. الخطر مش إن الكود يقع —
الخطر إن مسار يضيع في النقل، أو يفقد `@check_role` وهو بينتقل، والنظام
يفضل شغّال عادي ومحدش ياخد باله إن المسار بقى مفتوح للكل.

الصورة الذهبية في `tests/route_table.golden.json` (٤١٣ قاعدة).

لو الاختبار سقط:
  • **مسار ضاع** → إنت نسيته في النقل. رجّعه.
  • **حارس اتغيّر** → `@check_role`/`@rate_limit` اتشال أو اتعدّل. ده
    الحالة الخطيرة. راجعها بعينك قبل أي حاجة.
  • **مسار جديد** (مقصود) → حدّث الصورة:
        python tools/route_snapshot.py --write
    وقول في الكوميت ليه.
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import route_snapshot  # noqa: E402

GOLDEN = os.path.join(ROOT, 'tests', 'route_table.golden.json')


def test_patch_text_cannot_replace_a_real_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(route_snapshot, 'ROOT', str(tmp_path))
    live = "@bp.route('/sample')\n@check_role(['admin'])\ndef example(): pass\n"
    stale = live.replace("@check_role(['admin'])\n", '')
    (tmp_path / 'sample.py').write_text(live + 'patch = """\n' + stale + '"""\n', encoding='utf-8')
    assert route_snapshot._source_guards()['/sample']['example'] == ["@check_role(['admin'])"]
    (tmp_path / 'other.py').write_text(stale, encoding='utf-8')
    with pytest.raises(ValueError, match='Conflicting route guards'):
        route_snapshot._source_guards()


def _load():
    with open(GOLDEN, encoding='utf-8') as fh:
        return {(r['rule'], r['endpoint']): r for r in json.load(fh)}


@pytest.fixture(scope='module')
def tables():
    now = {(r['rule'], r['endpoint']): r for r in route_snapshot.snapshot()}
    return _load(), now


def test_no_route_went_missing(tables):
    old, now = tables
    missing = sorted(k[0] + '  (' + k[1] + ')' for k in old if k not in now)
    assert not missing, 'مسارات ضاعت في النقل:\n  ' + '\n  '.join(missing)


def test_no_guard_was_dropped(tables):
    """⚠️ أخطر واحد فيهم: مسار اتنقل وفقد الدور المسموح له."""
    old, now = tables
    broke = []
    for k, o in old.items():
        n = now.get(k)
        if n and o['guards'] != n['guards']:
            broke.append('%s (%s)\n      كان: %s\n      بقى: %s'
                         % (k[0], k[1], o['guards'] or '—', n['guards'] or '—'))
    assert not broke, 'حُرّاس اتغيّروا:\n  ' + '\n  '.join(broke)


def test_methods_did_not_change(tables):
    old, now = tables
    broke = ['%s  %s → %s' % (k[0], o['methods'], now[k]['methods'])
             for k, o in old.items() if k in now and o['methods'] != now[k]['methods']]
    assert not broke, 'ميثودز اتغيّرت:\n  ' + '\n  '.join(broke)


def test_the_snapshot_itself_is_not_empty():
    """⚠️ اختبار بيقارن بصورة فاضية اختبار مابيفشلش أبدًا."""
    old = _load()
    assert len(old) > 300, 'الصورة الذهبية ناقصة — عيد --write'
    assert sum(1 for r in old.values() if r['guards']) > 250, 'الحُرّاس مااتصوّروش'


def test_the_check_can_actually_fail(tables):
    """
    ⚠️ اختبار مايقدرش يفشل مش اختبار.

    بنزوّد مسار وهمي على الصورة ونتأكد إن المقارنة بتمسكه.
    """
    old, now = tables
    fake = dict(old)
    fake[('/api/__ghost__', 'ghost')] = {'rule': '/api/__ghost__', 'endpoint': 'ghost',
                                         'methods': ['GET'], 'guards': ["@check_role(['admin'])"]}
    assert [k for k in fake if k not in now] == [('/api/__ghost__', 'ghost')]


def test_queue_and_market_roles_are_recorded(tables):
    expected, current = tables
    for key in (('/api/agent/workflows/<uuid:workflow>/queue', 'update_workflow_queue'),
                ('/api/market-data/choices', 'market_choices'),
                ('/api/market-data/status', 'market_status'),
                ('/api/market-data/sales', 'market_sales')):
        assert current[key] == expected[key]
        assert any('check_role(' in guard for guard in current[key]['guards'])
