from decimal import Decimal
import pytest
from construction import clean, totals, validate, report, SPECS, DESKS, visible
from company_workflows import WorkflowError, AGENTS


def record(kind, **values):
    return dict(id=str(len(values)) + kind, kind=kind, **values)


def test_flow():
    items = [
        record("boq", qty=10, rate=90, cost=60),
        record("contract", amount=1000, retention=10),
        record("variation", amount=50, status="approved"),
        record("variation", amount=900, status="pending"),
        record("phase", qty=2, progress=50),
        record("phase", qty=1, progress=20),
        record("labour", qty=8, rate=12),
        record("equipment", qty=2, rate=10),
        record("supplier"),
        record("order", ref="0supplier", qty=20, rate=5, status="approved"),
        record("receipt", qty=20, ref="4order"),
        record("issue", qty=4, ref="2receipt"),
        record("subcontract", amount=300),
        record("subcert", amount=100, ref="1subcontract"),
        record("subpay", amount=40, ref="1subcontract"),
        record("certificate", amount=500),
        record("payment", amount=200),
    ]
    validate(items)
    k = totals(items)
    assert (k["bid"], k["budget"], k["contract"], k["progress"]) == (900, 600, 1050, 40)
    assert (k["cost"], k["stock"], k["due"], k["held"], k["subdue"]) == (236, 80, 250, 50, 60)
    assert k["forecast"] == 450 and k["paid"] == 200
    for bad in [
        record("issue", qty=17, ref="2receipt"),
        record("certificate", amount=551),
        record("subpay", amount=61, ref="1subcontract"),
        record("contract", amount=5),
        record("issue", qty=1, ref="x"),
        record("release", amount=51),
    ]:
        with pytest.raises(WorkflowError):
            validate(items + [bad])


def test_values_and_roles():
    for qty in ["NaN", "Infinity", "-2", "0", "1234567890123", "0.0001", True]:
        with pytest.raises(WorkflowError):
            clean("boq", dict(title="X", unit="m", qty=qty, rate=1, cost=1))
    assert "labour" not in visible("sales_agent")
    assert "daily" in visible("sales_agent")
    assert "payment" not in visible("manager")
    assert "payment" in visible("accountant")
    assert set(DESKS) == set(AGENTS)
    assert set(SPECS) >= {"daily", "tender", "safety", "handover"}
    assert len({report(p, {"title": "Demo"}, [], True, True) for p in DESKS}) == 11
    assert Decimal(
        str(totals([record("boq", qty="0.1", rate="0.1", cost="0.1")])["bid"])
    ) == Decimal("0.01")
