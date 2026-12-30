"""Read-only interpretation of the persisted source refresh receipts."""
import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

SOURCES = ("dari", "dxbinteract", "reelly")
# One daily run plus two hours for the browser and import to finish.
FRESHNESS = timedelta(hours=26)
REASONS = frozenset({
    "dari_counter_missing", "dari_export_timeout", "dari_export_count_mismatch",
    "dari_source_unavailable", "dari_unexpected_filter", "dari_export_failed",
    "source_navigation_changed", "market_import_unverified", "source_access_warning",
    "step_timeout", "source_step_failed", "reelly_full_catalog_key_required",
    "reelly_clients_trial_scope", "storage_low", "reelly_owner_login",
    "reelly_source_access_paused", "dubai_owner_login_required",
    "dubai_source_layout_changed", "reelly_import_incomplete", "reelly_import_receipt_missing",
    "reelly_clients_access", "reelly_clients_source_error", "reelly_clients_response_too_large",
    "reelly_clients_coverage_mismatch", "reelly_clients_market_mismatch", "reelly_clients_invalid_card",
    "reelly_clients_changed_during_read", "reelly_clients_db_verification",
    "reelly_clients_already_running", "reelly_clients_sync_failed",
})


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if instant.tzinfo is None:
            return instant.replace(tzinfo=timezone.utc)
        return instant.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        logger.debug("Ignored an invalid operational timestamp")
        return None


def _summary(item, now, disabled):
    item = item if isinstance(item, dict) else {}
    attempt = timestamp(item.get("last_attempt"))
    success = timestamp(item.get("last_success"))
    # Resuming a saved export can refresh the import clock days after capture.
    # Older Reelly browser receipts report counts without a capture timestamp.
    receipt = item.get("receipt")
    receipt = receipt if isinstance(receipt, dict) else {}
    captured = timestamp(receipt.get("captured_at"))
    if captured and captured > now:
        captured = None
    status = item.get("status")
    reason = item.get("reason")
    if disabled or item.get("enabled") is False:
        state = "disabled"
    elif status == "needs_attention":
        state = "failed"
    elif status == "running":
        state = "running" if attempt and timedelta(0) <= now - attempt <= FRESHNESS else "stale"
    elif status == "scheduled" and not success:
        state = "scheduled"
    elif (status not in ("completed", "completed_with_gaps", "scheduled")
          or not success or success > now or ("captured_at" in receipt and captured is None)):
        state = "unknown"
    elif now - min(success, captured or success) > FRESHNESS:
        state = "stale"
    elif status == "completed_with_gaps" or item.get("warnings") or receipt.get("coverage") == "visible_sample":
        state = "partial"
    else:
        state = "current"
    return {
        "state": state,
        "captured_at": captured.isoformat() if captured else None,
        "last_success": success.isoformat() if success and success <= now else None,
        "last_attempt": attempt.isoformat() if attempt and attempt <= now else None,
        "reason": reason if isinstance(reason, str) and reason in REASONS else None,
    }


def source_summary(snapshot, now):
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    rows = snapshot.get("sources")
    rows = rows if snapshot.get("executor") == "server" and isinstance(rows, dict) else {}
    return {name: _summary(rows.get(name), now, snapshot.get("enabled") is False)
            for name in SOURCES}


def refresh_status(org):
    """Keep the existing catalogue API and add the same assessment as the monitor."""
    import core

    snapshot = core.get_setting("source_refresh_server:" + str(org), None, fresh=True)
    if not isinstance(snapshot, dict):
        return None
    return {**snapshot, "health": source_summary(snapshot, datetime.now(timezone.utc))}
