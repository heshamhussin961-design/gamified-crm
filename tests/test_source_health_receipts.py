"""The job's completion time and the age of the imported data can differ."""
from datetime import datetime, timedelta, timezone

import pytest

from source_health import source_summary
from tools.server_sources.run import public_state

NOW = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)


def summary(name, receipt, **changes):
    item = {"status": "completed", "last_success": NOW.isoformat(), "receipt": receipt}
    return source_summary(public_state({name: {**item, **changes}}), NOW)[name]


def test_resumed_capture_uses_source_age_even_after_successful_import():
    item = summary("dari", {"captured_at": "2026-12-19T09:00:00+04:00", "coverage": "full_export",
                            "created": False, "internal": "private-log-path"})
    assert item["state"] == "stale"
    assert item["captured_at"] == "2026-12-19T05:00:00+00:00"
    assert item["last_success"] == NOW.isoformat()
    assert "private-log-path" not in str(item)


def test_receipt_cannot_replace_success_or_mask_failed_attempt():
    receipt = {"captured_at": NOW.isoformat()}
    assert summary("reelly", receipt, last_success=None)["state"] == "unknown"
    old = (NOW - timedelta(days=2)).isoformat()
    assert summary("reelly", receipt, last_success=old)["state"] == "stale"
    assert summary("reelly", receipt, status="needs_attention")["state"] == "failed"
    assert summary("dxbinteract", receipt, enabled=False)["state"] == "disabled"


@pytest.mark.parametrize("value", [None, 1337, "bad-input", "2026-12-24T11:00:00Z",
                                   "0001-01-01T00:00:00+04:00"])
def test_malformed_or_future_capture_time_is_never_current(value):
    item = summary("dari", {"captured_at": value})
    assert item["state"] == "unknown"
    assert item["captured_at"] is None


def test_reelly_browser_without_capture_timestamp_preserves_legacy_contract():
    item = summary("reelly", {"source_count": 15, "captured": 15, "source_complete": True})
    assert item["state"] == "current"
    assert item["captured_at"] is None


def test_visible_sample_cannot_be_presented_as_a_full_refresh():
    sample = {"captured_at": "2026-12-23T09:01:00Z", "coverage": "visible_sample",
              "rows": 300, "source_total": 376}
    assert summary("dxbinteract", sample)["state"] == "partial"
    assert summary("dxbinteract", sample, enabled=False)["state"] == "disabled"
    assert summary("dari", {**sample, "rows": 376, "coverage": "full_export"})["state"] == "current"


@pytest.mark.parametrize("reason", [
    "dubai_source_layout_changed", "reelly_import_incomplete", "reelly_import_receipt_missing",
    "reelly_clients_access", "reelly_clients_source_error", "reelly_clients_response_too_large",
    "reelly_clients_coverage_mismatch", "reelly_clients_market_mismatch", "reelly_clients_invalid_card",
    "reelly_clients_changed_during_read", "reelly_clients_db_verification",
    "reelly_clients_already_running", "reelly_clients_sync_failed",
])
def test_known_supervisor_reasons_survive_projection(reason):
    source = "reelly" if reason.startswith("reelly") else "dxbinteract"
    assert summary(source, {}, status="needs_attention", reason=reason)["reason"] == reason


def test_reason_prefix_alone_does_not_authorize_disclosure():
    item = summary("reelly", {}, status="needs_attention", reason="reelly_clients_private_error")
    assert item["reason"] is None
