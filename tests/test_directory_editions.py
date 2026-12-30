"""Publication changes never combine rows from two editions or a private inventory."""
import hashlib
import json

import pytest
import core

URL = "/api/shared-projects"
AUTH = {"Authorization": "Bearer test-token"}


@pytest.fixture
def edition(tmp_path, monkeypatch):
    file = tmp_path / "approved.json"
    monkeypatch.setenv("BARQ_SHARED_PROJECTS_FILE", str(file))
    monkeypatch.setattr(core, "get_tenant", lambda: None)
    monkeypatch.setattr(core, "_org_for_user", lambda uid: "subscriber-a")

    def put(version, count, pin=None):
        projects = [
            {"id": f"p{i}", "name": f"{version} {i}", "developer": "QA", "city": "دبي"}
            for i in range(count)
        ]
        raw = json.dumps({"kind": "barq-public-projects-v1", "projects": projects}).encode()
        file.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        monkeypatch.setenv("BARQ_SHARED_PROJECTS_SHA256", pin or digest)
        return digest
    return put


@pytest.mark.parametrize("size", [0, 1, 12, 13, 24, 25])
def test_publication_paging_and_rollback(client, edition, size):
    digest = edition("First", 25)
    def page(offset):
        response = client.get(URL, headers=AUTH, query_string={
            "offset": offset, "limit": 12, "q": "دبي", "with_revision": "1"
        })
        assert response.status_code == 200
        assert "no-store" in response.headers["Cache-Control"]
        return response.get_json()["data"]
    original = page(12)
    assert original["revision"] == digest and original["total"] == 25
    edition("Next", size, pin=digest)
    denied = client.get(URL + "?with_revision=1", headers=AUTH)
    assert denied.status_code == 503 and b"First" not in denied.data
    new = edition("Next", size)
    pages = [page(i) for i in (0, 12, 24)]
    assert all(p["revision"] == new and p["total"] == size for p in pages)
    assert [r["name"] for p in pages for r in p["projects"]] == [f"Next {i}" for i in range(size)]
    edition("First", 25, pin=digest)
    assert page(12) == original


def test_membership_checked_on_each_request(client, edition, monkeypatch):
    edition("Public", 2)
    for company, status in [("subscriber-a", 200), (None, 403), ("subscriber-b", 200)]:
        monkeypatch.setattr(core, "_org_for_user", lambda uid, org=company: org)
        response = client.get(URL + "?with_revision=1", headers=AUTH)
        assert response.status_code == status
        assert (b"Public" in response.data) == (status == 200)


def test_legacy_shape_unchanged(client, edition):
    edition("Public", 10)
    assert set(client.get(URL, headers=AUTH).get_json()["data"]) == {"projects", "total", "available"}
