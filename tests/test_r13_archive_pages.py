"""Estate document pagination checks. Synthetic rows with a tiny REST cap."""
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("change", ["edit", "insert", "remove"])
def test_archive_scan_restarts_on_drift(client, admin_supabase, monkeypatch, change):
    from modules import profile

    records = [dict(id=str(i), title="Sample", entity_type="general") for i in range(7)]
    offsets, signed = [], []
    original = admin_supabase.table

    class Documents:
        def select(self, *_):
            return self

        def is_(self, *_):
            return self

        def order(self, *_, **__):
            return self

        def range(self, start, end):
            self.start = start
            return self

        def execute(self):
            result = [dict(item) for item in records[self.start:self.start + 2]]
            offsets.append(self.start)
            if len(offsets) == 1:
                if change == "edit":
                    records[0]["title"] = "Updated"
                elif change == "insert":
                    records.insert(0, dict(id="new", title="Inserted", entity_type="general"))
                else:
                    records.pop(0)
            return SimpleNamespace(data=result)

    monkeypatch.setattr(admin_supabase, "table", lambda name: Documents() if name == "documents" else original(name))
    monkeypatch.setattr(profile, "_gate_document_download", lambda item: signed.append(item["id"]))
    headers = {"Authorization": "Bearer fixture"}
    stale = client.get("/api/documents?page=2&per_page=2", headers=headers)
    assert stale.status_code == 409 and not stale.json.get("documents") and not signed
    retry = client.get("/api/documents?page=2&per_page=2", headers=headers)
    assert retry.status_code == 200 and retry.json["documents"] == [dict(row, owner_name=None) for row in records[2:4]]
    assert signed == [rec["id"] for rec in records[2:4]]
