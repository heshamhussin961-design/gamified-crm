"""Exercise local reads through the actual PostgREST query builder, without a server."""
import httpx
import pytest

from db_client import _LocalDB


@pytest.fixture()
def local(monkeypatch):
    requests = []

    def respond(_transport, request):
        requests.append((request.method, str(request.url), request.headers.get("authorization")))
        if len(requests) == 1:
            raise httpx.RemoteProtocolError("Server disconnected", request=request)
        return httpx.Response(200, json=[{"id": 11}])

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    db = _LocalDB("https://scoped-db.example.test")
    db._client.auth("fake-test-only")
    try:
        yield db, requests
    finally:
        db._client.session.close()


def test_read_after_peer_disconnect_keeps_filters_and_scope(local):
    db, sent = local
    result = db.table("leads").select("id").eq("organization_id", "tenant-a").execute()
    assert result.data == [{"id": 11}]
    assert len(sent) == 2 and sent[0] == sent[1]
    assert "organization_id=eq.tenant-a" in sent[1][1]
    assert sent[1][2] == "Bearer fake-test-only"


@pytest.mark.parametrize("action", [
    lambda db: db.table("leads").insert({"name": "sample"}),
    lambda db: db.table("leads").update({"name": "sample"}).eq("id", 1),
    lambda db: db.table("leads").delete().eq("id", 1),
    lambda db: db.rpc("test_write", {}),
    lambda db: db._client.rpc("test_read", {}, get=True),
])
def test_no_replay_of_mutations_or_rpcs(local, action):
    db, sent = local
    with pytest.raises(httpx.RemoteProtocolError):
        action(db).execute()
    assert len(sent) == 1


@pytest.mark.parametrize(("error", "expected"), [
    (httpx.RemoteProtocolError("Server disconnected"), 2),
    (httpx.RemoteProtocolError("illegal status line"), 1),
    (httpx.ReadTimeout("slow"), 1),
])
def test_persistent_failure_is_visible_and_bounded(local, monkeypatch, error, expected):
    db, sent = local

    def fail(_, request):
        sent.append(request.method)
        raise error

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    with pytest.raises(type(error)):
        db.table("leads").select("id").execute()
    assert sent == ["GET"] * expected
