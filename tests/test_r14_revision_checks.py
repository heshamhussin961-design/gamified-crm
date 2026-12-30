"""Synthetic capped REST reads. Reject early drift without accepting a changed tail."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from modules.report_rows import ReportRowsChanged, read_revenue_page


@pytest.fixture
def table():
    rows = [dict(id=i, amount=3, label="Synthetic") for i in range(1001)]
    offsets = []

    class Table:
        def order(self, key):
            assert key == "id"
            return self

        def range(self, start, end):
            self.start = start
            return self

        def execute(self):
            offsets.append(self.start)
            if len(offsets) == 18 and state.mutate:
                state.mutate(rows)
            return SimpleNamespace(data=[q.copy() for q in rows[self.start:self.start+61]], count=len(rows))

    state = SimpleNamespace(mutate=None, records=rows, calls=offsets, source=Table)
    return state


def read(table, revision=None):
    totals = []
    rows, count, token = read_revenue_page(
        table.source, 1000, 1000,
        expected_revision=revision, accumulate=lambda row: totals.append(row["amount"]),
    )
    return rows, count, token, sum(totals)


@pytest.mark.parametrize("index", [0, 99, 100, 999, 1000])
def test_offset_change_early_or_tail(table, index):
    table.mutate = lambda rows: rows[index].update(label="Revised")
    with pytest.raises(ReportRowsChanged):
        read(table)
    # A change at the end must be seen even past a digest boundary.
    if index < 100:
        assert len(table.calls) == 19
    elif index == 100:
        assert len(table.calls) == 21
    else:
        assert len(table.calls) == 34


def test_unchanged_exact_bytes_and_totals(table):
    page, count, token, total = read(table)
    canonical = b"".join(json.dumps(r, sort_keys=True).encode() + b"\n" for r in table.records)
    assert (page, count, total) == ([table.records[-1]], 1001, 3003)
    assert token == hashlib.sha256(canonical).hexdigest()
    assert len(table.calls) == 34
    assert read(table, token)[2] == token
    assert len(table.calls) == 68


def test_expired_revision_discloses_nothing(table):
    with pytest.raises(ReportRowsChanged):
        read(table, "x"*64)
    assert len(table.calls) == 17
