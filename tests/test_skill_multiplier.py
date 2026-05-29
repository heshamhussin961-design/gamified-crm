"""Tests for get_skill_xp_multiplier — applies unlocked skill effects to XP."""


def test_no_skills_returns_one(fake_supabase):
    import app
    fake_supabase.set_table_default('employee_skills', [])
    assert app.get_skill_xp_multiplier('emp-1', 'call_made') == 1.0


def test_call_skill_applies(fake_supabase):
    import app
    fake_supabase.set_table_default('employee_skills', [
        {'skill_nodes': {'effect': {'call_xp_mult': 1.1}}},
    ])
    assert app.get_skill_xp_multiplier('emp-1', 'call_made') == 1.1


def test_deal_skill_takes_highest(fake_supabase):
    import app
    fake_supabase.set_table_default('employee_skills', [
        {'skill_nodes': {'effect': {'deal_xp_mult': 1.10}}},
        {'skill_nodes': {'effect': {'deal_xp_mult': 1.20}}},
    ])
    assert app.get_skill_xp_multiplier('emp-1', 'deal_closed') == 1.20


def test_non_matching_effect_ignored(fake_supabase):
    import app
    # node has a call multiplier but the action is a deal → no match
    fake_supabase.set_table_default('employee_skills', [
        {'skill_nodes': {'effect': {'call_xp_mult': 1.5}}},
    ])
    assert app.get_skill_xp_multiplier('emp-1', 'deal_closed') == 1.0


def test_action_without_mapping_returns_one(fake_supabase):
    import app
    assert app.get_skill_xp_multiplier('emp-1', 'meeting_held') == 1.0


def test_no_employee_returns_one(fake_supabase):
    import app
    assert app.get_skill_xp_multiplier(None, 'call_made') == 1.0
