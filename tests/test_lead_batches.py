from datetime import datetime, timezone, timedelta
import lead_batches


def test_only_all_fifty_recorded_results_complete_a_batch():
    assert not lead_batches.complete(50, 49)
    assert not lead_batches.complete(49, 49)
    assert lead_batches.complete(50, 50)


def test_assignment_policy_does_not_enable_other_companies(monkeypatch):
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'company-a')
    assert lead_batches.enabled('company-a')
    assert not lead_batches.enabled('company-b')
    assert not lead_batches.enabled(None)


def test_contact_evidence_requires_an_actual_result_since_this_assignment():
    now = datetime.now(timezone.utc)
    assert lead_batches.valid_outcome('no_answer', now, now)
    assert not lead_batches.valid_outcome('new', now, now)
    assert not lead_batches.valid_outcome('interested', now-timedelta(seconds=1), now)
    assert not lead_batches.valid_outcome('whatsapp_sent', now, now)


def test_explicit_batch_pause_stops_allocation_without_touching_other_agents(monkeypatch):
    monkeypatch.setenv('LEAD_BATCHES_ENABLED', '1')
    monkeypatch.setenv('DEFAULT_ORG_ID', 'company-a')
    monkeypatch.setenv('LEAD_BATCHES_PAUSED', '1')
    assert lead_batches.tick('company-a') == {'enabled': True, 'assigned': 0, 'paused': True}
