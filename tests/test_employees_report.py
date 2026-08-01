"""
تقرير الموظفين + رأي عمر.

القاعدة الأهم اللي بتحرسها الاختبارات دي: **الفرق بين اللي مش شغّال
واللي مش معاه شغل**. الاتنين شكلهم واحد في الأرقام (صفر حركة)، والفرق
بينهم هو الفرق بين اتهام عادل واتهام ظالم.
"""

import agent_brain as ab


def _v(**kw):
    base = dict(name='حد', open_leads=10, counted=5, per_day=0.4,
                days_below=0, evaluated=True, outcomes={}, target=1)
    base.update(kw)
    return ab.employee_verdict(**base)


def test_no_leads_is_not_blamed():
    """مالوش ليدز = مش تقصير. لازم الحكم يقول ده صراحة."""
    txt = _v(open_leads=0, counted=0, evaluated=False)
    assert 'مش تقصير' in txt
    assert 'مامتوزّعش' in txt


def test_under_supplied_points_at_distribution():
    txt = _v(open_leads=2, counted=0, evaluated=False)
    assert 'وزّع عليه' in txt


def test_idle_with_real_workload_is_named_plainly():
    """معاه شغل ومش بيلمسه — الحكم مايلفّش."""
    txt = _v(open_leads=11, counted=0)
    assert '11' in txt and 'صفر حركة' in txt


def test_working_agent_gets_credit():
    txt = _v(open_leads=60, counted=25, per_day=1.8, days_below=0)
    assert 'شغّال' in txt and 'فوق الحد' in txt


def test_verdict_never_mentions_money():
    """عمر مايتكلمش في فلوس — حتى في تقييم الموظفين."""
    for kw in (dict(open_leads=0, counted=0, evaluated=False),
               dict(open_leads=11, counted=0),
               dict(open_leads=60, counted=25, per_day=1.8)):
        txt = _v(**kw)
        for money in ('مرتب', 'راتب', 'عمولة', 'جنيه', 'فلوس', 'خصم'):
            assert money not in txt, money


def test_team_verdict_leads_with_distribution_when_that_is_the_problem():
    """
    نظام بيشتكي من كسل الناس وهو مش موزّع عليهم شغل بيوجّه صاحبه
    للحتة الغلط. لما أكتر من نص الفريق مالوش شغل، ده اللي يتقال الأول.
    """
    rows = [{'name': f'a{i}', 'open_leads': 0, 'actions_counted': 0,
             'evaluated': False} for i in range(7)]
    rows.append({'name': 'ريم', 'open_leads': 66, 'actions_counted': 25,
                 'evaluated': True})
    txt = ab.team_verdict(rows, target=1)
    assert 'التوزيع' in txt
    assert 'مش هيغيّر ده' in txt


def test_team_verdict_names_the_genuinely_idle():
    rows = [{'name': 'asaad', 'open_leads': 11, 'actions_counted': 0,
             'evaluated': True},
            {'name': 'ريم', 'open_leads': 66, 'actions_counted': 25,
             'evaluated': True}]
    txt = ab.team_verdict(rows, target=1)
    assert 'asaad' in txt
    assert 'ريم' in txt   # كأنشط واحد


def test_team_verdict_survives_empty():
    assert ab.team_verdict([], target=1)


def test_report_route_is_privileged(client, fake_supabase):
    fake_supabase.set_table_default('employees', {'role': 'sales_agent'})
    res = client.get('/api/reports/employees',
                     headers={'Authorization': 'Bearer fake-token'})
    assert res.status_code == 403
