"""A missing metric is never a real zero or an unrestricted error for the model."""
import logging
from unittest.mock import MagicMock

import agent_tools
import meta_ads


def test_marketing_plan_scopes_sources_to_requested_period(monkeypatch):
    query = MagicMock()
    query.select.return_value = query.eq.return_value = query.gte.return_value = query.limit.return_value = query
    query.execute.return_value.data = [{"source": "referral", "status": "interested"}]
    db = MagicMock()
    db.table.return_value = query
    monkeypatch.setattr(agent_tools, "db", db)
    monkeypatch.setattr(agent_tools, "_iso_days_ago", lambda days: f"since-{days}")
    monkeypatch.setattr(meta_ads, "account_summary", lambda **kw: {"ok": True, "summary": {}})
    monkeypatch.setattr(agent_tools, "team_performance", lambda **kw: {
        "team": [], "totals": {"customer_contacts": 0, "agents_with_zero_contact": 0, "leads_never_contacted": 0}
    })
    monkeypatch.setattr(agent_tools, "revenue_summary", lambda **kw: {})
    result = agent_tools.marketing_inputs(days=7)
    query.gte.assert_called_once_with("created_at", "since-7")
    assert result["lead_sources"][0]["engaged"] == 1


def test_marketing_failures_are_observable_without_model_or_log_leakage(monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise RuntimeError("private-db-detail")
    db = MagicMock()
    db.table.side_effect = fail
    monkeypatch.setattr(agent_tools, "db", db)
    monkeypatch.setattr(meta_ads, "account_summary", fail)
    monkeypatch.setattr(agent_tools, "team_performance", fail)
    monkeypatch.setattr(agent_tools, "revenue_summary", fail)
    with caplog.at_level(logging.WARNING):
        result = agent_tools.marketing_inputs()
    for key in ("lead_sources", "ads", "capacity", "revenue"):
        assert key not in result and result[key + "_error"]
        assert key in caplog.text
    assert "private-db-detail" not in str(result) + caplog.text
