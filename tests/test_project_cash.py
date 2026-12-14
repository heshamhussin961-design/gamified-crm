from decimal import Decimal

import pytest

from company_workflows import WorkflowError
from construction import clean, totals, validate, visible


def test_partial_cash_on_cost_and_edit():
    cost = dict(kind="labour", id="a", date="2026-01-01", qty="2.5", rate="10")
    paid = dict(kind="disbursement", id="p", ref="a", date=cost["date"], amount="5")
    balance = dict(paid, id="q", amount="20")
    items = [cost, paid, balance]
    validate(items)
    assert totals([cost])["cash_out"] == 0
    assert totals(items)["cost"] == totals(items)["cash_out"] == 25
    assert totals([cost, paid])["cash_net"] == -5
    assert totals([cost, dict(paid, amount="4.99")])["cash_out"] == Decimal("4.99")
    for invalid in [
        dict(cost, qty="2"),
        dict(cost, kind="subcert"),
        dict(cost, date="2026-01-02"),
        dict(cost, kind="order", status="pending"),
    ]:
        with pytest.raises(WorkflowError):
            validate([invalid, paid, balance])
    with pytest.raises(WorkflowError):
        validate([cost, paid, dict(balance, amount="20.01")])
    assert "disbursement" not in visible("manager")
    assert "disbursement" in visible("accountant")


@pytest.mark.parametrize("kind", ["payment", "subpay", "disbursement"])
def test_only_actual_cash(kind):
    body = dict(date="2026-01-01", ref="row", title="Paid", amount="1.25", method="cash")
    assert clean(kind, body)["method"] == "cash"
    for invalid in [dict(body, date="2999-01-01"), dict(body, method="pending")]:
        with pytest.raises(WorkflowError):
            clean(kind, invalid)
