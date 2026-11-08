"""
تقرير الموظفين + رأي صائب.

القاعدة الأهم اللي بتحرسها الاختبارات دي: **الفرق بين اللي مش شغّال
واللي مش معاه شغل**. الاتنين شكلهم واحد في الأرقام (صفر حركة)، والفرق
بينهم هو الفرق بين اتهام عادل واتهام ظالم.
"""

import agent_brain as ab
import re
import pytest


@pytest.mark.parametrize('changes', [dict(open_leads=0), dict(evaluated=False), dict(counted=0), dict(days_below=8), dict(days_below=4), dict(outcomes={'answered':1,'no_answer':4}), dict(outcomes={'answered':4})])
def test_english_employee_assessment_keeps_all_generated_prose_english(changes):
    result=_v(language='en',**changes)
    assert result and not re.search('[\u0600-\u06ff]',result)


def test_english_team_summary_preserves_names_without_translating_records():
    rows=[{'name':'Jane','open_leads':0,'actions_counted':0,'evaluated':False}]*3
    rows+=[{'name':'Sam','open_leads':10,'actions_counted':0,'evaluated':True},
           {'name':'Ali','open_leads':10,'actions_counted':5,'evaluated':True}]
    result=ab.team_verdict(rows,1,language='en')
    assert all(s in result for s in ('allocation','Sam','Ali'))
    assert not re.search('[\u0600-\u06ff]',result)
    assert ab.team_verdict([],1,language='en')=='No active sales agents.'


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
    """صائب مايتكلمش في فلوس — حتى في تقييم الموظفين."""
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


def test_timeline_uses_the_same_narration_as_the_agent_feed():
    """
    السرد في صفحة الموظفين لازم يكون بنفس دالة «صائب بيحكي» — مش
    نسخة تانية. نسختين من نفس الكلام بتفترقوا بعد أول تعديل.
    """
    txt = ab.narrate('call_made', 'omar', 'محمد هجرسي')
    assert 'omar' in txt and 'محمد هجرسي' in txt
    assert '📞' in txt


def test_narration_covers_every_counted_action():
    """
    أي أكشن بيتحسب في الحد لازم يكون له سرد — وإلا السطر بيطلع
    «ℹ️ حد عمل حركة (status_changed)» وده مش كلام بني آدمين.
    """
    import sales_targets as st
    for action in st.COUNTED_ACTIONS:
        txt = ab.narrate(action, 'حد', 'عميل')
        assert '(' + action + ')' not in txt, action
