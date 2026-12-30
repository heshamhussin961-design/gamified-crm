"""Server jobs must report usable results, not just a running timer."""
from datetime import datetime, timedelta, timezone

import pytest

import company_workflow_store as store
from modules import system_health
from source_health import source_summary

NOW = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)
H = {"Authorization": "Bearer test-token"}


def receipt(**sources):
    return {"enabled": True, "executor": "server", "sources": sources}


def test_admin_sees_only_company_job_state_and_last_valid_save(client, admin_supabase, monkeypatch):
    import core
    from flask import request

    last = (NOW - timedelta(days=4)).isoformat()
    monkeypatch.setattr(core, "get_tenant", lambda: "tenant-one")
    real_setting = core.get_setting

    def setting(key, *args, **kwargs):
        if not key.startswith("source_refresh_server:"):
            return real_setting(key, *args, **kwargs)
        assert key == "source_refresh_server:tenant-one"
        assert kwargs.get("fresh") is True
        assert request.user_id == "test-user-id"
        return receipt(
            dari={"status": "needs_attention", "reason": "dari_counter_missing", "last_success": last,
                  "receipt": {"internal": "not-for-users"}},
            dxbinteract={"enabled": False, "status": "completed", "last_success": last},
            reelly={"status": "completed", "last_success": last},
        )

    monkeypatch.setattr(core, "get_setting", setting)
    monkeypatch.setattr(system_health, "_now", lambda: NOW, raising=False)
    res = client.get("/api/admin/system-health", headers=H)
    assert res.status_code == 200
    ops = res.get_json()["data"]["operations"]
    assert ops["sources"]["dari"]["last_success"] == last
    assert ops["sources"]["dari"]["reason"] == "dari_counter_missing"
    assert ops["sources"]["dxbinteract"]["state"] == "disabled"
    assert ops["sources"]["reelly"]["state"] == "stale"
    assert "not-for-users" not in str(ops)


@pytest.mark.parametrize(("entry", "state"), [
    (None, "unknown"),
    ({"status": "completed", "last_success": "broken"}, "unknown"),
    ({"status": "completed", "last_success": "2026-12-23T08:00:00Z"}, "current"),
    ({"status": "completed", "last_success": "2026-12-21T08:00:00Z"}, "stale"),
    ({"status": "completed_with_gaps", "last_success": "2026-12-23T08:00:00Z"}, "partial"),
    ({"status": "running", "last_attempt": "2026-12-19T12:00:00Z"}, "stale"),
    ({"status": "running", "last_attempt": "2026-12-23T09:30:00Z"}, "running"),
    ({"status": "needs_attention", "reason": "internal-only-string"}, "failed"),
])
def test_source_state_does_not_treat_stale_partial_or_disabled_as_success(entry, state):
    item = source_summary(receipt(dari=entry), NOW)["dari"]
    assert item["state"] == state
    assert "internal-only-string" not in str(item)


def test_agent_health_uses_authorized_scope_and_keeps_failures_local(client, admin_supabase, monkeypatch):
    import core

    def unavailable(org, user):
        assert (org, user) == ("tenant-one", "test-user-id")
        raise RuntimeError("not-for-users")

    monkeypatch.setattr(core, "get_tenant", lambda: "tenant-one")
    monkeypatch.setattr(store, "operations", unavailable, raising=False)
    res = client.get("/api/admin/system-health", headers=H)
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["operations"]["agents"] == {"known": False}
    assert "not-for-users" not in str(data)
    assert "sources" in data["operations"]
    monkeypatch.setattr(store, "operations", lambda org, user: {"blocked": 1, "waiting": 11})
    assert client.get("/api/admin/system-health", headers=H).get_json()["data"]["operations"]["agents"] == {
        "known": True, "blocked": 1, "waiting": 11
    }


@pytest.mark.parametrize("uploaded", [True, False, None])
def test_backup_remote_setting_is_not_upload_evidence(monkeypatch, tmp_path, uploaded):
    import json
    monkeypatch.setenv("FILE_STORAGE_PATH", str(tmp_path))
    folder = tmp_path / "_system"
    folder.mkdir()
    saved = {"at": NOW.isoformat(), "ok": True, "db_bytes": 1250000, "remote": True}
    if uploaded is not None:
        saved["remote_uploaded"] = uploaded
    (folder / "backup_status.json").write_text(json.dumps(saved), encoding="utf8")
    state = system_health._backup(NOW)
    assert state["remote"] is True
    assert state["remote_uploaded"] is uploaded


def test_invalid_local_timestamps_do_not_break_operational_view(monkeypatch, tmp_path):
    monkeypatch.setenv("FILE_STORAGE_PATH", str(tmp_path))
    folder = tmp_path / "_system"
    folder.mkdir()
    (folder / "backup_status.json").write_text('{"ok":"false","at":"2026-12-23T13:30:00"}')
    assert system_health._backup(NOW)["stale"]
    assert not system_health._backup(NOW)["ok"]
    (folder / "backup_status.json").write_text("[]")
    assert not system_health._backup(NOW)["known"]
    (folder / "alerts.jsonl").write_text('[]\n{"at":"2026-12-23T10:30:00"}\n')
    assert system_health._alerts(NOW)["last_24h"] == 1


def test_monitor_checks_each_source_without_storage_or_replaying_jobs(monkeypatch):
    import core
    from scripts import monitor
    monkeypatch.setattr(monitor, "_now", lambda: NOW)
    monkeypatch.setattr(core, "get_tenant", lambda: "org-one")
    state = receipt(
        dari={"status": "needs_attention", "reason": "dari_counter_missing"},
        reelly={"status": "completed", "last_success": NOW.isoformat()},
        dxbinteract={"enabled": False, "status": "completed"},
    )
    def read(key, *args, **kwargs):
        assert key == "source_refresh_server:org-one"
        return state
    monkeypatch.setattr(core, "get_setting", read)
    checks = monitor.source_checks()
    assert [check["ok"] for check in checks] == [False, False, True]
    assert "dari_counter_missing" in checks[0]["detail"]
    assert "disabled" in checks[1]["detail"]
    state["sources"]["reelly"]["last_success"] = (NOW - timedelta(days=2)).isoformat()
    assert not monitor.source_checks()[2]["ok"]


def test_temporary_job_state_is_not_a_recovery(monkeypatch):
    import core
    from scripts import monitor
    import alerting

    previous = {"تحديث DARI": False}
    state = receipt(
        dari={"status": "running", "last_attempt": NOW.isoformat()},
        reelly={"status": "scheduled"}, dxbinteract={"status": "scheduled"},
    )
    messages = []
    monkeypatch.setattr(core, "get_tenant", lambda: "org-one")
    monkeypatch.setattr(core, "get_setting", lambda *a, **kw: state)
    monkeypatch.setattr(monitor, "_now", lambda: NOW)
    monkeypatch.setattr(monitor, "CHECKS", [])
    disk = {"checks": previous}
    monkeypatch.setattr(monitor, "_load_state", lambda: disk.copy())
    monkeypatch.setattr(monitor, "_save_state", disk.update)
    monkeypatch.setattr(alerting, "send", lambda *a, **kw: messages.append(kw["key"]))
    assert not monitor.run()["fixed"] and not messages
    assert disk["checks"] == previous
    state["sources"]["dari"].update(status="completed", last_success=NOW.isoformat())
    assert monitor.run()["fixed"] == ["تحديث DARI"]
    assert not monitor.run()["fixed"]
    assert messages == ["monitor_fix_تحديث DARI"]


@pytest.mark.parametrize(("path", "module", "query", "source"), [
    ("/api/market-data/status", "market_data", "status", "dari"),
    ("/api/offplan/catalog/status", "offplan_catalog", "overview", "reelly"),
])
def test_catalogues_use_same_freshness_as_admin(client, admin_supabase, monkeypatch, path, module, query, source):
    import core
    import importlib
    monkeypatch.setattr(core, "get_tenant", lambda: "org-one")
    monkeypatch.setattr(importlib.import_module(module), query, lambda org: {})
    real = core.get_setting
    def get(key, *args, **kwargs):
        if key == 'source_refresh_server:org-one':
            return receipt(**{source: {"status": "completed", "last_success": "2021-01-01T00:00:00Z"}})
        return real(key, *args, **kwargs)
    monkeypatch.setattr(core, "get_setting", get)
    res = client.get(path, headers=H)
    assert res.status_code == 200
    body = res.get_json()["data"]["server_refresh"]
    assert body["sources"][source]["status"] == "completed"
    assert body["health"][source]["state"] == "stale"
