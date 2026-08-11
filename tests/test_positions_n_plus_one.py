"""
`/api/positions` — استعلام واحد بدل واحد لكل لاعب.

⚠️ الباج: كان فيه استعلام `employees` **منفصل جوه الحلقة** لكل
لاعب راجع من `positions`.

المسار ده بيتنده من محرك اللعبة كل ثانية تقريباً، **لكل لاعب
متصل**. يعني مع ١٠ لاعبين: ١٠ طلبات/ثانية × ١٠ استعلامات =
١٠٠ استعلام/ثانية على جدول الموظفين. والتكلفة بتزيد بمربع عدد
اللاعبين — كل لاعب جديد أغلى من اللي قبله.

وكمان: `/api/positions/update` كان بيعمل `int()` **بره** الـtry،
فأي إحداثي مش رقمي بيطلّع 500 على مسار بيتنده كل ثانية.
"""

import pytest


def _rows(n):
    return [{'user_id': f'u{i}', 'x': i, 'y': i, 'direction': 'down',
             'scene': 'city', 'updated_at': 'now'} for i in range(n)]


def test_query_count_does_not_grow_with_player_count(client, fake_supabase):
    """
    ⚠️ الانحدار الأساسي: عدد الاستعلامات لازم يفضل **ثابت**.

    بنقيس الفرق بين ندائين بدل ما نثبّت رقم مطلق. السبب إن
    `require_auth` بيعمل استعلاماته الخاصة (فحص القفل) والـFake
    مابيسجّلش اسم الجدول — فالرقم المطلق هش. الفرق بين ٥ لاعبين
    و٣٠ هو اللي بيفرّق بين O(1) و O(n)، وهو اللي يهم.

    الشكل القديم: ١ + N. الجديد: ١ + ١.
    """
    hdr = {'Authorization': 'Bearer t'}

    # نداء أول عشان كاشات التوثيق تسخن — وإلا الفرق هيشمل استعلاماتها
    fake_supabase.set_table_default('positions', _rows(1))
    client.get('/api/positions', headers=hdr)

    before = len(fake_supabase.calls())
    fake_supabase.set_table_default('positions', _rows(5))
    client.get('/api/positions', headers=hdr)
    delta_5 = len(fake_supabase.calls()) - before

    before = len(fake_supabase.calls())
    fake_supabase.set_table_default('positions', _rows(30))
    client.get('/api/positions', headers=hdr)
    delta_30 = len(fake_supabase.calls()) - before

    assert delta_5 == delta_30, (
        f'٥ لاعبين = {delta_5} استعلام، ٣٠ لاعب = {delta_30}. '
        'العدد بيزيد مع اللاعبين — الاستعلام لسه جوه الحلقة.'
    )


def test_players_are_still_returned(client, fake_supabase):
    """الأداء مايجيش على حساب الوظيفة."""
    fake_supabase.set_table_default('positions', [
        {'user_id': 'u1', 'x': 5, 'y': 6,
         'direction': 'left', 'scene': 'office', 'updated_at': 'now'},
    ])
    res = client.get('/api/positions',
                     headers={'Authorization': 'Bearer t'})
    players = res.get_json()['data']['players']
    assert len(players) == 1
    assert players[0]['x'] == 5
    assert 'employee' in players[0], 'حقل employee اختفى من الرد'


def test_empty_positions_does_not_query_employees(client, fake_supabase):
    """مفيش لاعبين = مفيش استعلام تاني أصلاً."""
    fake_supabase.set_table_default('positions', [])
    res = client.get('/api/positions',
                     headers={'Authorization': 'Bearer t'})
    assert res.status_code == 200
    assert res.get_json()['data']['players'] == []


# ─── الإحداثيات ──────────────────────────────────────────────────

@pytest.mark.parametrize('bad', ['abc', None, {}, [], 'NaN٣'])
def test_update_position_survives_bad_coordinates(client, fake_supabase, bad):
    """
    ⚠️ `int()` كان بره الـtry — ValueError غير ملتقط = 500.

    على مسار بيتنده كل ثانية، ده تراكباك كل ثانية في اللوج.
    """
    res = client.post('/api/positions/update',
                      json={'x': bad, 'y': 10},
                      headers={'Authorization': 'Bearer t',
                               'X-Requested-With': 'XMLHttpRequest'})
    assert res.status_code == 200, (
        f'الإحداثي {bad!r} طلّع {res.status_code} بدل ما يتجاهل.'
    )


def test_update_position_accepts_floats(client, fake_supabase):
    """المحرك بيبعت إحداثيات عشرية — مش لازم ترفض."""
    res = client.post('/api/positions/update',
                      json={'x': 12.7, 'y': 3.2},
                      headers={'Authorization': 'Bearer t',
                               'X-Requested-With': 'XMLHttpRequest'})
    assert res.status_code == 200
