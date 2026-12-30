"""Readiness and the actual adapter must agree without sending a model request."""
import sys
from types import SimpleNamespace

import pytest

import company_workflow_store as store
import core
import openai_company_agents as adapter


@pytest.mark.parametrize(
    "primary,secondary,chosen",
    [
        (None, None, None),
        ("fixture-main", None, "fixture-main"),
        (None, "fixture-alt", "fixture-alt"),
        ("fixture-main", "fixture-alt", "fixture-main"),
        ("", "fixture-alt", "fixture-alt"),
    ],
    ids=["absent", "primary", "alternate", "precedence", "empty-primary"],
)
def test_model_configuration_is_not_a_live_probe(
    client, fake_supabase, monkeypatch, primary, secondary, chosen
):
    fake_supabase.set_table_default(
        "employees", [{"id": "test-user-id", "role": "owner", "is_active": True}]
    )
    monkeypatch.setattr(core, "get_tenant", lambda: "sample-organization")
    monkeypatch.setattr(store, "worker_status", lambda: {"available": True})
    calls = []
    monkeypatch.setitem(
        sys.modules, "openai", SimpleNamespace(OpenAI=lambda **options: calls.append(options))
    )
    for name, value in (("OPENAI_API_KEY", primary), ("OPENAI_KEY", secondary)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    response = client.get(
        "/api/agent/workflows/readiness", headers={"Authorization": "Bearer fake-token"}
    )
    assert response.status_code == 200
    assert not calls
    data = response.get_json()["data"]
    assert data["configuration_is_not_connectivity_proof"] is True
    assert data["provider"] == "openai"
    assert len(set(data["roles"])) == 11
    assert "fixture-" not in response.get_data(as_text=True)
    if chosen:
        adapter.client()
        assert len(calls) == 1 and calls[0]["api_key"] == chosen
    else:
        with pytest.raises(RuntimeError):
            adapter.client()
        assert not calls
    assert data["openai_configured"] is bool(chosen)

@pytest.mark.parametrize("secondary", [None, "fixture-alt"], ids=["empty", "no-switch"])
def test_whitespace_is_not_configured(client, fake_supabase, monkeypatch, secondary):
    fake_supabase.set_table_default(
        "employees", [{"id": "test-user-id", "role": "owner", "is_active": True}]
    )
    monkeypatch.setattr(core, "get_tenant", lambda: "sample-organization")
    monkeypatch.setattr(store, "worker_status", lambda: {"available": False})
    monkeypatch.setenv("OPENAI_API_KEY", "  ")
    if secondary:
        monkeypatch.setenv("OPENAI_KEY", secondary)
    else:
        monkeypatch.delenv("OPENAI_KEY", raising=False)
    calls = []
    monkeypatch.setitem(
        sys.modules, "openai", SimpleNamespace(OpenAI=lambda **options: calls.append(options))
    )
    response = client.get(
        "/api/agent/workflows/readiness", headers={"Authorization": "Bearer fake-token"}
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["openai_configured"] is False
    with pytest.raises(RuntimeError):
        adapter.client()
    assert not calls
