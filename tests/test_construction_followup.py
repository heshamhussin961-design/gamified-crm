from decimal import Decimal

import pytest

import construction as c
from company_workflows import WorkflowError


def test_followup_window_and_closed_items(monkeypatch):
    monkeypatch.setattr(c, "today", lambda: "2026-12-28")
    items = [
        dict(kind="task", id="1", title="one", status="open", due="2026-12-27", person="A"),
        dict(kind="phase", id="2", title="two", progress="50", qty="3", due="2026-12-28"),
        dict(kind="phase", id="3", title="done", progress="100", qty="1", due="2026-12-20"),
        dict(kind="warranty", id="4", title="four", status="closed", due="2026-12-26"),
        dict(kind="snag", id="5", title="five", status="open", due="2027-01-03"),
        dict(kind="task", id="6", title="six", status="open", due="2027-01-04"),
        dict(kind="tender", id="7", title="bid", status="won", due="2026-12-01"),
    ]
    board = c.followup(items, c.today())
    assert board["progress"] == Decimal("62.50")
    assert board["late"] == c.totals(items)["overdue"] == 1
    assert [r["id"] for r in board["actions"]] == ["1", "2", "5"]
    assert board["actions"][0]["person"] == "A"
    assert board["open"] == 4
    assert not c.followup([], c.today())["actions"]


def test_handover_requires_real_completion_and_contract():
    phase = dict(kind="phase", id="a", progress="100", qty="100000")
    almost = dict(kind="phase", id="b", progress="99.99", qty="1")
    handover = dict(kind="handover", id="c", status="final")
    assert c.totals([phase, almost])["progress"] < 100
    c.check_handover([phase, handover], True)
    for rows, contract in [
        ([phase, handover], False),
        ([phase, almost, handover], True),
        ([handover], True),
        ([phase, handover, dict(kind="snag", status="open")], True),
    ]:
        with pytest.raises(WorkflowError):
            c.check_handover(rows, contract)


def test_subcontract_payments_use_balance_on_payment_date():
    sub = dict(kind="subcontract", id="sc", amount=100, date="2026-01-01")
    cert = dict(kind="subcert", id="c", ref="sc", amount=100, date="2026-01-10")
    paid = dict(kind="subpay", id="p", ref="sc", amount=60, date="2026-01-09")
    with pytest.raises(WorkflowError):
        c.validate([sub, cert, paid])
    c.validate([sub, dict(paid, date="2026-01-10"), cert])
