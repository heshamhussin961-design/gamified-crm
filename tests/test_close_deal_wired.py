"""
قفل الصفقة بيدّي XP فعلاً.

المشكلة اللي بتحلها
───────────────────
في نظام كل فكرته إن الشغل بيتحوّل لنقاط، **أهم فعل في اليوم كان
بيعدّي من غير أي مكافأة**.

الواجهة كانت بتقفل الصفقة عن طريق تغيير حالة الليد:

    PATCH /api/leads/<id>/status   { status: 'closed_won' }

والمسار ده بيكتب في `actions_log` بـ`xp_earned: 0` و
`coins_earned: 0`، ومابينديش `award_xp_and_coins`، ومابيزوّدش
`total_deals`. ودالة `change_lead_status` في القاعدة كمان مابتدّيش
حاجة (اتأكدنا من `schema_local.sql`).

والمسار اللي بيدّي المكافأة — `/api/actions/close-deal`، بمضاعف
قيمة الصفقة وساعة الطاقة ومهارات الموظف — كان موجود ومظبوط
و**مالوش أي مستهلك في أي واجهة**. اتكشف بـ`tools/audit_wiring.py`.

يعني المندوب يقفل صفقة بمليون، عدّاد صفقاته مايتحركش، ولوحة الشرف
مابتشوفهوش.

واتكشف معاه حاجتين في نفس المسار:
  • مفيش فحص ملكية — أي مندوب يقفل صفقة على ليد زميله وياخد الـXP.
  • مفيش منع تكرار — ضغطتين = XP وعدّاد صفقات مرتين.
"""
import re

import pytest
from tests._server_src import server_src  # noqa: E402

AUTH = {'Authorization': 'Bearer t'}


@pytest.fixture
def app_src():
    return server_src()


@pytest.fixture
def ui_src():
    with open('static/js/app/02-lead-reassign.js', encoding='utf-8') as fh:
        return fh.read()


# ═══════════ الواجهة بقت بتنده المسار الصح ═══════════

def test_ui_calls_close_deal_for_a_won_deal(ui_src):
    m = re.search(r'async function changeLeadStatus\(\)\s*\{(.*?)\n\}',
                  ui_src, re.S)
    assert m, 'مالقيناش changeLeadStatus'
    body = m.group(1)
    assert "'/api/actions/close-deal'" in body, \
        'قفل الصفقة لسه بيعدّي من مسار الحالة — يعني صفر XP'
    assert "status === 'closed_won'" in body


def test_ui_still_uses_the_status_route_for_everything_else(ui_src):
    """الحالات التانية مالهاش علاقة — لازم تفضل على مسارها."""
    m = re.search(r'async function changeLeadStatus\(\)\s*\{(.*?)\n\}',
                  ui_src, re.S)
    assert '/status' in m.group(1)


def test_deal_value_is_asked_for(ui_src):
    """المكافأة بتتضاعف بقيمة الصفقة — من غيرها بتتحسب على صفر."""
    m = re.search(r'async function changeLeadStatus\(\)\s*\{(.*?)\n\}',
                  ui_src, re.S)
    assert 'deal_value' in m.group(1)


# ═══════════ المسار بيدّي المكافأة ═══════════

def test_close_deal_awards_xp_and_counts_the_deal(app_src):
    m = re.search(r"\ndef close_deal\(\):(.*?)\n@(?:app|bp)\.route", app_src, re.S)
    assert m
    body = m.group(1)
    assert 'award_xp_and_coins' in body
    assert 'increment_employee_counter' in body
    assert "'total_deals'" in body


def test_status_route_does_not_also_award(app_src):
    """
    ⚠️ لو المسارين الاتنين بقوا بيدّوا، الضغطة الواحدة بتحسب مرتين.
    الواجهة بتنده واحد بس، والاختبار ده بيمنع إن حد «يصلّح» التاني
    كمان من غير ما ينتبه.
    """
    m = re.search(r"\ndef update_lead_status\(lead_id\):(.*?)\n@(?:app|bp)\.route",
                  app_src, re.S)
    assert m
    assert 'award_xp_and_coins' not in m.group(1)


# ═══════════ الحارسين الجديدين ═══════════

def test_close_deal_checks_lead_ownership(app_src):
    """
    من غير الفحص ده أي مندوب يقفل صفقة على ليد زميله وياخد الـXP.
    """
    m = re.search(r"\ndef close_deal\(\):(.*?)\n@(?:app|bp)\.route", app_src, re.S)
    assert 'lead_guard(lead_id)' in m.group(1), \
        'قفل الصفقة من غير فحص ملكية الليد'


def test_close_deal_refuses_an_already_won_lead(app_src):
    """ضغطتين على نفس الليد مايدّوش المكافأة مرتين."""
    m = re.search(r"\ndef close_deal\(\):(.*?)\n@(?:app|bp)\.route", app_src, re.S)
    body = m.group(1)
    assert "== 'closed_won'" in body
    assert '409' in body


def test_telesales_still_blocked(app_src):
    """المنع القديم مايضيعش مع التعديل."""
    m = re.search(r"\ndef close_deal\(\):(.*?)\n@(?:app|bp)\.route", app_src, re.S)
    assert "'telesales'" in m.group(1)
