"""
«وزّعلي ليدز» — من كلام لتنفيذ.

**المشكلة اللي بيحلها:**
التوزيع كان موجود كزرار بيظهر لوحده لما الليدز الملهاش صاحب تعدّي
٥٠٠. لو الأونر كتب الطلب بنفسه، الكلمة «ليدز» كانت بتوديه لتقرير
الليدز — فبيرد بتقرير على طلب تنفيذ، ويبان كأنه مش فاهم.

⚠️ ومع ذلك صائب **لسه مابيوزّعش لوحده**. بيجهّز الزرار وبس.
"""

import agent_brain


class _Res:
    def __init__(self, data=None, count=None):
        self.data, self.count = data, count


class _Q:
    def __init__(self, db, table):
        self._db, self._t = db, table

    def __getattr__(self, _):
        return lambda *a, **k: self

    def execute(self):
        return _Res(self._db.rows.get(self._t, []), self._db.counts.get(self._t, 0))


class _DB:
    def __init__(self, rows=None, counts=None):
        self.rows, self.counts = rows or {}, counts or {}

    def table(self, t):
        return _Q(self, t)

    def rpc(self, *a, **k):
        return _Q(self, 'rpc')


def _ask(q, role='owner', db=None):
    return agent_brain.answer(db or _DB(), q, role=role)


def test_distribute_is_recognised():
    """أهم اختبار: الطلب مايتفهمش على إنه سؤال تقرير."""
    for phrasing in ('وزعلي ليدز على الموظفين', 'وزّع الليدز',
                     'عايز توزيع ليدز', 'distribute leads'):
        assert _ask(phrasing)['topic'] == 'distribute', phrasing


def test_distribute_beats_leads_topic():
    """
    «ليدز» موجودة في الطلب. الترتيب في `_TOPICS` هو اللي بيحسم،
    والاختبار ده بيثبّته — عشان إعادة ترتيب القاموس بعدين تقع هنا
    مش عند المستخدم.
    """
    assert _ask('وزعلي ليدز')['topic'] == 'distribute'
    assert _ask('الليدز عاملة إيه')['topic'] == 'leads'


def test_agent_proposes_but_does_not_execute():
    """صائب بيرجّع **اقتراح**، والتنفيذ محتاج ضغطة."""
    r = _ask('وزعلي ليدز', db=_DB(counts={'leads': 900},
                                  rows={'employees': [{'id': 'a'}, {'id': 'b'}]}))
    assert r['suggestions'], 'المفروض يرجّع زرار تنفيذ'
    assert r['suggestions'][0]['key'] == 'distribute_batch'


def test_sales_agent_cannot_distribute():
    """التوزيع قرار إداري — المندوب مايوزّعش على زمايله."""
    r = _ask('وزعلي ليدز', role='sales_agent')
    assert r['topic'] == 'distribute'
    assert not r['suggestions'], 'المندوب اتدّى زرار تنفيذ!'
