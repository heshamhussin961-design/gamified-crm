"""The opt-in profile must not skip the archive or appointment sources."""
import sys

import pytest

from scripts import migrate_to_local as transfer

REQUIRED = ('appointments',)


def test_extended_includes_all_archive_tables_without_changing_legacy_selection():
    selected = transfer.EXTENDED_TABLES
    assert selected[:len(transfer.ALL_TABLES)] == transfer.ALL_TABLES
    assert len(set(selected)) == len(selected)
    for table in ('offplan_source_data', 'offplan_catalog_assets', 'offplan_sync_runs',
                  'offplan_translation_cache', 'offplan_translation_batches', 'offplan_translation_budgets'):
        assert selected.index('offplan_projects') < selected.index(table)
    for table in REQUIRED:
        assert table not in transfer.ALL_TABLES
        assert selected.index('leads') < selected.index(table)
        assert selected.index('employees') < selected.index(table)
    assert 'actions_log' in selected and 'lead_notes' in selected


def test_custom_subset_cannot_silently_override_full_request(monkeypatch):
    monkeypatch.setattr('sys.argv', ['migrate_to_local.py', '--profile', 'extended', '--tables', 'leads'])
    monkeypatch.setattr(transfer, 'load_dotenv', lambda: pytest.fail('should fail before configuration'))
    with pytest.raises(SystemExit) as rejected:
        transfer.main()
    assert rejected.value.code == 2


@pytest.mark.parametrize('profile', ['legacy', 'extended'])
def test_profile_drives_cli_selection_without_contacting_services(monkeypatch, profile):
    from types import SimpleNamespace

    args = [] if profile == 'legacy' else ['--profile', 'extended']
    monkeypatch.setattr('sys.argv', ['migrate_to_local.py', '--dry-run', *args])
    monkeypatch.setattr(transfer, 'load_dotenv', lambda: None)
    for key in ('SUPABASE_URL', 'SUPABASE_SERVICE_KEY', 'LOCAL_PG_DSN'):
        monkeypatch.setenv(key, 'synthetic')
    monkeypatch.setitem(sys.modules, 'supabase', SimpleNamespace(create_client=lambda *_: object()))
    monkeypatch.setattr(transfer.psycopg2, 'connect', lambda *_: SimpleNamespace(close=lambda: None))
    observed = []

    def preview(_source, _dest, tables, dry_run):
        assert dry_run
        observed.extend(tables)
        return 0

    monkeypatch.setattr(transfer, 'migrate_tables', preview)
    transfer.main()
    assert observed == (transfer.ALL_TABLES if profile == 'legacy' else transfer.EXTENDED_TABLES)
