"""Bounded fake REST pages. No external accounts or actual records."""
from types import SimpleNamespace

import pytest


@pytest.fixture
def ledger(client, admin_supabase, monkeypatch):
    monkeypatch.setenv("REAL_ESTATE_ENABLED", "0")
    demo = [
        dict(id=i, amount=i, category="service" if i != 5 else "other", status="paid")
        for i in range(1, 6)
    ]
    demo[1]["status"] = "cancelled"
    demo[3]["status"] = "pending"
    data = SimpleNamespace(rows=demo, calls=[], failure=None, mid=None)

    class Query:
        start = 0

        def select(self, fields, count=None):
            self.fields = fields
            self.filters = {}
            self.exact = count == "exact"
            return self

        def eq(self, key, val):
            self.filters[key] = val
            return self

        def order(self, *args, **kwargs):
            return self

        def limit(self, *_):
            return self

        def range(self, start, end):
            self.start = start
            return self

        def execute(self):
            data.calls.append((self.start, self.filters, self.fields))
            if data.failure and "creators" in self.fields:
                err = RuntimeError("fixture")
                err.code = data.failure
                raise err
            view = [row for row in demo if all(row[k] == v for k, v in self.filters.items())]
            payload = [dict(row) for row in view[self.start:self.start + 2]]
            if len(data.calls) == 1 and data.mid:
                data.mid(demo)
            return SimpleNamespace(data=payload, count=len(view) if self.exact else None)

    original = admin_supabase.table
    monkeypatch.setattr(admin_supabase, "table", lambda name: Query() if name == "revenues" else original(name))

    def read(**query):
        return client.get("/api/revenues", query_string={"per_page": 2, **query},
                          headers={"Authorization": "Bearer fixture"})

    data.read = read
    return data


def test_pages_balances(ledger):
    first = ledger.read().json["data"]
    assert (first["count"], first["paid"], first["pending"], first["total"]) == (5, 9, 4, 13)
    last = ledger.read(page=3, expected_revision=first["revision"]).json["data"]
    assert last["revision"] == first["revision"] and [x["id"] for x in last["revenues"]] == [5]


def test_missing_join_keeps_filters(ledger):
    ledger.failure = "PGRST200"
    body = ledger.read(category="service").json["data"]
    assert body["count"] == 4 and body["total"] == 8
    assert all(call[1] == {"category": "service"} for call in ledger.calls)


def test_other_failure_does_not_widen_filter(ledger):
    ledger.failure = "unreachable"
    assert ledger.read(category="service").status_code == 503
    assert len(ledger.calls) == 1


CHANGES = [
    lambda rows: rows[0].update(amount=99),
    lambda rows: rows.append(dict(id=6, amount=3, category="other", status="paid")),
    lambda rows: rows.pop(),
]


@pytest.mark.parametrize("change", CHANGES, ids=("update", "add", "remove"))
def test_stale_second_page_retry(ledger, change):
    first = ledger.read().json["data"]
    change(ledger.rows)
    stale = ledger.read(page=2, expected_revision=first["revision"])
    assert stale.status_code == 409 and not stale.json.get("data")
    retry = ledger.read().json["data"]
    assert retry["revision"] != first["revision"]
    assert ledger.read(page=2, expected_revision=retry["revision"]).status_code == 200


@pytest.mark.parametrize("change", CHANGES, ids=("update", "add", "remove"))
def test_change_mid_scan(ledger, change):
    ledger.mid = change
    result = ledger.read()
    assert result.status_code == 409 and not result.json.get("data")


@pytest.mark.parametrize("invalid", [{"month":"2026-14"}, {"page":0}, {"per_page":0}])
def test_guard_page(ledger, invalid):
    assert ledger.read(**invalid).status_code == 400 and not ledger.calls
