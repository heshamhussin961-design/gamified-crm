from decimal import Decimal

import pytest

import construction as c
from construction_erp import stage, summary, restricted, agent_snapshot


def entry(kind, **data):
    return dict(id=kind, kind=kind, title="demo", **data)


def test_contract_lifecycle_not_just_tender_or_quote():
    items = []
    for expected, row in [
        ("survey", entry("survey")),
        ("tender", entry("tender", status="submitted")),
        ("quote", entry("quote", status="approved", amount=800)),
        ("signed", entry("contract", amount=900, retention=10)),
        ("execution", entry("phase", qty=1, progress=70, due="2026-01-01")),
        ("handover", entry("handover", status="initial")),
        ("delivered", entry("handover", status="final")),
    ]:
        items.append(row)
        assert stage(items) == expected
    assert stage([entry("tender", status="lost")]) == "lost"
    assert stage([entry("quote", status="rejected")]) == "lost"


def test_project_report_scope_and_cash():
    project = dict(
        id="p", title="Title", engineer="Site", due="2025-01-01", source_lead="L", client="Name"
    )
    items = [
        entry("contract", amount=900, retention=10),
        entry("payment", amount=250),
        entry("certificate", amount=400),
        entry("expense", amount=75),
        entry("task", status="open", due="2025-01-01", person="P"),
    ]
    for role in ("owner", "accountant", "admin", "manager", "sales_agent"):
        result = summary(project, items, role, "2026-01-01")
        assert result["late"] == 1
        if role in c.FINANCE:
            assert result["money"]["due"] == Decimal("110")
            assert result["money"]["cost"] == 75
        else:
            assert "money" not in result
        if role == "sales_agent":
            assert "source_lead" not in result and "client" not in result
        brief = agent_snapshot([result], "farah", role)
        assert "client" not in str(brief) and "money" not in str(brief)


@pytest.mark.parametrize(
    "path",
    [
        "/api/offplan/projects",
        "/api/market-data",
        "/api/listings",
        "/api/developers",
        "/api/owners",
        "/api/transactions",
        "/api/agent/ask",
        "/api/public/offer/<token>",
        "/api/external-sales",
        "/api/projects",
    ],
)
def test_industry_boundary(path):
    assert restricted(path)
    assert not restricted("/api/construction")
    assert not restricted("/api/agent/persona-chat")
    assert not restricted("/api/accounts/overview")
