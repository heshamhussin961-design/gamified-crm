#!/usr/bin/env python3
"""
migrate_to_local.py — Migrate data from Supabase to local PostgreSQL.

Usage:
  python scripts/migrate_to_local.py                    # migrate all tables
  python scripts/migrate_to_local.py --tables leads,employees  # specific tables
  python scripts/migrate_to_local.py --dry-run          # preview only
    python scripts/migrate_to_local.py --profile extended --dry-run  # also require booking and archive tables
  python scripts/migrate_to_local.py --storage          # also migrate Storage files

Requires:
  - SUPABASE_URL + SUPABASE_SERVICE_KEY in .env (source)
  - LOCAL_PG_DSN in .env (destination, e.g. postgres://alsaeb:pass@localhost:5432/alsaeb)
  - pip install supabase psycopg2-binary
"""

import argparse
import hashlib
import json
import os
import sys
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql


# Tables to migrate (in dependency order — parents before children)
ALL_TABLES = [
    'organizations',
    'employees',
    'teams',
    'team_members',
    'projects',
    'ad_campaigns',  # leads.ad_campaign_id references this table
    'leads',
    'lead_notes',
    'lead_status_history',
    'lead_handoffs',
    'actions_log',
    'whatsapp_messages',
    'message_templates',
    'leaderboard',
    'quests',
    'store_items',
    'employee_purchases',
    'competitions',
    'competition_participants',
    'activity_feed',
    'rate_limit_log',
    'admin_audit_log',
    'push_subscriptions',
    'permissions',
    'role_permissions',
    'subscriptions',
    'stripe_events',
    'mfa_audit',
    'documents',
    'bot_conversations',
    'bot_messages',
    'bot_outreach',
    'job_applications',
    'developers',
    'owners',
    'listings',
    'offplan_projects',
    'offplan_source_data',
    'offplan_catalog_assets',
    'offplan_sync_runs',
    'offplan_translation_cache',
    'offplan_translation_batches',
    'offplan_translation_budgets',
    'offers',
    'offer_items',
    'transactions',
    'workflows',
    'lead_rotation_rules',
    'custom_fields',
    'custom_field_values',
    'kpi_targets',
    'positions',
    'badges',
    'user_badges',
    'hot_lead_events',
    'high_fives',
    'power_hours',
    'daily_highlights',
    'attendance',
    'webhooks',
    'milestone_claims',
    'branch_progress',
    'skill_nodes',
    'employee_skills',
    'seasons',
    'season_participants',
    'trade_offers',
    'wa_accounts',
    'wa_chats',
    'wa_messages',
    'invoices',
    'email_log',
    'system_error_logs',
]


# Keep the legacy list stable. This profile deliberately fails on either end
# if required booking or catalog tables are absent. Files still require --storage.
EXTENDED_TABLES = ALL_TABLES + ['appointments']


class MigrationError(RuntimeError):
    """A table could not be copied exactly. Never expose row values in the CLI."""


def _identity(cur, table, *, for_write=False):
    cur.execute("""
        SELECT a.attname, COALESCE(a.attnum = ANY((i.indkey::smallint[])[0:i.indnkeyatts - 1]), false)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        LEFT JOIN pg_index i ON i.indrelid = c.oid AND i.indisprimary
        WHERE n.nspname = current_schema() AND c.relname = %s
          AND c.relkind IN ('r','p') AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum
    """, (table,))
    fields = dict(cur.fetchall())
    if not fields:
        hint = 'check the Real-Estate catalog migrations' if table.startswith('offplan_') else 'check destination and migrations'
        raise MigrationError(f'{table}: destination table missing; {hint}')
    keys = [name for name, primary in fields.items() if primary]
    # Both checked-in schemas use this specific unique index, not a primary key.
    # Do not generalize to arbitrary indexes or silently skip historical NULLs.
    if not keys and table == 'leaderboard':
        if for_write:
            # Keep the nullable unique-key check stable through verification.
            cur.execute('LOCK TABLE leaderboard IN SHARE ROW EXCLUSIVE MODE')
        cur.execute("""
            SELECT 1 FROM pg_index i
            JOIN pg_class t ON t.oid = i.indrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN pg_attribute e ON e.attrelid = t.oid AND e.attnum = i.indkey[0]
            JOIN pg_attribute p ON p.attrelid = t.oid AND p.attnum = i.indkey[1]
            WHERE n.nspname = current_schema() AND t.relname = 'leaderboard'
              AND i.indisunique AND i.indisvalid AND i.indisready AND i.indimmediate
              AND i.indnkeyatts = 2 AND i.indpred IS NULL AND i.indexprs IS NULL
              AND e.attname = 'employee_id' AND e.atttypid = 'uuid'::regtype
              AND p.attname = 'period' AND p.atttypid = 'text'::regtype
        """)
        if cur.fetchone():
            cur.execute('SELECT 1 FROM leaderboard WHERE employee_id IS NULL OR period IS NULL LIMIT 1')
            if cur.fetchone():
                raise MigrationError('leaderboard: null identity in destination; review before transfer')
            keys = ['employee_id', 'period']
    if not keys:
        raise MigrationError(f'{table}: no primary key for stable paging and verification')
    return fields, keys


def _copy_batch(cur, table, keys, columns, rows, dry_run):
    # Use the destination types for timestamps, JSON, arrays and numerics.
    # Check only supplied columns. Defaults for genuinely new columns may differ.
    name = sql.Identifier(table)
    fields = sql.SQL(', ').join(map(sql.Identifier, columns))
    source = sql.SQL('jsonb_populate_recordset(NULL::{}, %s::jsonb)').format(name)
    values = (json.dumps(rows, ensure_ascii=False, allow_nan=False),)
    primary = sql.SQL(', ').join(map(sql.Identifier, keys))

    def cols(alias):
        return sql.SQL(', ').join(sql.Identifier(alias, field) for field in columns)

    if dry_run:
        # A source row matching an existing primary key is safe only when all
        # supplied fields match. No inserts, trigger runs or sequence changes.
        cur.execute(sql.SQL("""
            SELECT count(*) FROM {} AS src
            JOIN {} AS dest USING ({})
            WHERE ROW({}) IS DISTINCT FROM ROW({})
        """).format(source, name, primary, cols('src'), cols('dest')), values)
        if cur.fetchone()[0]:
            raise MigrationError(f'{table}: key collision or changed values; no overwrite allowed')
        return 0
    cur.execute(sql.SQL("""
        INSERT INTO {} ({}) SELECT {} FROM {}
        ON CONFLICT DO NOTHING
    """).format(name, fields, fields, source), values)
    inserted = cur.rowcount
    cur.execute(sql.SQL("""
        SELECT count(*) FROM {} AS src
        JOIN {} AS dest USING ({})
        WHERE ROW({}) IS NOT DISTINCT FROM ROW({})
    """).format(source, name, primary, cols('src'), cols('dest')), values)
    if cur.fetchone()[0] != len(rows):
        raise MigrationError(f'{table}: key collision or changed values; no overwrite allowed')
    return inserted


def _source_pages(client, table, keys):
    offset = 0
    expected = None
    while True:
        query = client.table(table).select('*', count='exact')
        for key in keys:
            query = query.order(key)
        response = query.range(offset, offset + 999).execute()
        rows = response.data
        if not isinstance(rows, list) or not isinstance(response.count, int):
            raise MigrationError(f'{table}: source did not return rows with an exact count')
        if expected is None:
            expected = response.count
        if response.count != expected or offset + len(rows) > expected:
            raise MigrationError(f'{table}: source count changed during import')
        if not rows:
            if offset != expected:
                raise MigrationError(f'{table}: incomplete source page at offset {offset}')
            break
        yield rows
        offset += len(rows)
        if offset == expected:
            break


def _record_page(digest, rows):
    # Frame each JSON record, independent of the API page size and object key order.
    for row in rows:
        canonical = json.dumps(row, sort_keys=True, allow_nan=False, ensure_ascii=False,
                               separators=(',', ':'))
        digest.update(canonical.encode('utf-8'))
        digest.update(b'\n')


def _copy_table(client, cur, table, dry_run):
    fields, keys = _identity(cur, table, for_write=not dry_run)
    offset = inserted = 0
    columns = None
    seen = set()
    digest = hashlib.sha256()
    for rows in _source_pages(client, table, keys):
        if columns is None:
            columns = list(rows[0])
            unknown = sorted(set(columns) - fields.keys())
            if unknown:
                raise MigrationError(f'{table}: destination lacks columns {", ".join(unknown)}')
        for row in rows:
            if set(row) != set(columns):
                raise MigrationError(f'{table}: inconsistent source columns')
            identity = tuple(row.get(k) for k in keys)
            if None in identity or identity in seen:
                raise MigrationError(f'{table}: missing or repeated source identity at offset {offset}')
            if table == 'leaderboard' and not any(fields.values()):
                try:
                    valid = str(UUID(str(identity[0]))) == identity[0] and isinstance(identity[1], str)
                except ValueError:
                    valid = False
                if not valid:
                    raise MigrationError('leaderboard: noncanonical source identity')
            seen.add(identity)
        _record_page(digest, rows)
        inserted += _copy_batch(cur, table, keys, columns, rows, dry_run)
        offset += len(rows)
    return keys, digest.digest(), offset, inserted


def migrate_tables(supabase_client, pg_conn, tables, dry_run=False):
    """Commit the selected set together. Stop on any missing or conflicting row."""
    if pg_conn.autocommit:
        raise MigrationError('Use a transactional destination connection')
    table = 'selection'
    try:
        receipts = []
        with pg_conn.cursor() as cur:
            for table in tables:
                receipts.append((table, *_copy_table(supabase_client, cur, table, dry_run)))
        # Offset paging can skip a record without changing the total. Re-read
        # after the last dependent table, before any commit. This detects drift,
        # but a frozen source is still required for a guaranteed snapshot.
        total = 0
        for table, keys, expected, count, inserted in receipts:
            digest = hashlib.sha256()
            for rows in _source_pages(supabase_client, table, keys):
                _record_page(digest, rows)
            if digest.digest() != expected:
                raise MigrationError(f'{table}: source changed during import; retry with a stable snapshot')
            if dry_run:
                print(f'{table}: {count} rows read; preview checked existing primary keys, '
                      'no inserts or full constraint checks')
                total += count
            else:
                print(f'{table}: {count} verified, {inserted} new, {count - inserted} identical')
                total += inserted
        if dry_run:
            pg_conn.rollback()
        else:
            pg_conn.commit()
        return total
    except Exception as exc:
        pg_conn.rollback()
        if isinstance(exc, MigrationError):
            raise
        code = getattr(exc, 'pgcode', None) or type(exc).__name__
        raise MigrationError(f'{table}: transfer failed ({code}); transaction rolled back') from exc


def migrate_table(supabase_client, pg_conn, table_name, dry_run=False):
    """Single-table API retained for callers with existing parent rows."""
    return migrate_tables(supabase_client, pg_conn, [table_name], dry_run)


def _storage_keys(bucket):
    """List every prefix in stable order, even when a server caps the page size."""
    pending = ['']
    while pending:
        prefix = pending.pop()
        offset, names = 0, set()
        while True:
            page = bucket.list(path=prefix, options={
                'limit': 100, 'offset': offset, 'sortBy': {'column': 'name', 'order': 'asc'},
            })
            if not isinstance(page, list):
                raise MigrationError('Storage listing unavailable')
            if not page:
                break
            for item in page:
                row = item if isinstance(item, dict) else vars(item)
                name = row.get('name')
                if (not isinstance(name, str) or not name or name in ('.', '..') or '/' in name
                        or '\\' in name or name in names or len(prefix) + len(name) > 4096):
                    raise MigrationError('Invalid or repeated storage entry')
                names.add(name)
                key = f'{prefix}/{name}' if prefix else name
                if row.get('id', '') is None and row.get('metadata') is None:
                    pending.append(key)
                else:
                    yield key, row.get('metadata') or {}
            offset += len(page)


def _save_migrated_file(store, root, manifest, bucket, key, data, metadata):
    if not isinstance(data, bytes) or int(metadata.get('size', len(data))) != len(data):
        raise MigrationError('Invalid or incomplete file')
    identity = hashlib.sha256(json.dumps([bucket, key]).encode()).hexdigest()
    digest = hashlib.sha256(data).hexdigest()
    safe = store._safe_name(key.rsplit('/', 1)[-1])
    # save_bytes uses random names and writes unconditionally. Keep its extension,
    # name and containment guards but use exclusive deterministic destinations.
    store._check_extension(safe, 'documents')
    relative = f'documents/{identity}_{safe}'
    path = store.get_abs_path(relative)
    record = manifest / (identity + '.json')
    expected = {'bucket': bucket, 'key': key, 'sha256': digest, 'file_size': len(data),
                'storage_path': relative, 'file_url': f'{store.FILE_STORAGE_URL}/{relative}',
                'file_name': safe, 'mime_type': metadata.get('mimetype') or 'application/octet-stream'}
    if record.is_symlink() or path != root / relative:
        raise MigrationError('Unexpected migration path')
    existed = record.exists()
    if existed and json.loads(record.read_text(encoding='utf8')) != expected:
        raise MigrationError('Source or mapping changed')
    if not path.exists():
        with path.open('xb') as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    with path.open('rb') as saved:
        if hashlib.file_digest(saved, 'sha256').hexdigest() != digest:
            raise MigrationError('Local contents differ')
    if not existed:
        # Separate immutable receipts allow restart after any completed file.
        with os.fdopen(os.open(record, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       'w', encoding='utf8') as output:
            json.dump(expected, output, ensure_ascii=False)
            output.flush()
            os.fsync(output.fileno())
    return 'reused' if existed else 'saved'


def migrate_storage(supabase_client, dry_run=False):
    """Copy only. Never rewrite CRM URLs. Run against a quiescent source.

    The private .<upload-root>.migration sibling holds one mapping per object.
    Replays re-download to verify content. Changed objects, partial disk writes
    and malformed receipts require operator review, never silent replacement.
    Storage runs after the separate database transaction has already committed.
    """
    from pathlib import Path

    import storage_local

    totals = {'seen': 0, 'saved': 0, 'reused': 0}
    try:
        root = Path(storage_local.FILE_STORAGE_PATH).resolve()
        manifest = root.with_name(f'.{root.name}.migration')
        if not dry_run:
            if manifest.is_symlink():
                raise MigrationError('Invalid receipt directory')
            storage_local.init_storage()
            manifest.mkdir(mode=0o700, exist_ok=True)
            if manifest.resolve() != manifest or (os.name != 'nt' and manifest.stat().st_mode & 0o077):
                raise MigrationError('Receipt directory must be private')
        seen_buckets = set()
        for entry in supabase_client.storage.list_buckets():
            name = entry.get('name') if isinstance(entry, dict) else entry.name
            if not name or name in seen_buckets:
                raise MigrationError('Invalid bucket listing')
            seen_buckets.add(name)
            bucket = supabase_client.storage.from_(name)
            for key, metadata in _storage_keys(bucket):
                totals['seen'] += 1
                storage_local._check_extension(key.rsplit('/', 1)[-1], 'documents')
                if not dry_run:
                    result = _save_migrated_file(storage_local, root, manifest, name, key,
                                                 bucket.download(key), metadata)
                    totals[result] += 1
        # Each unique source above verified exactly one receipt. Extras mean
        # that a previously migrated bucket or object is no longer listed.
        if not dry_run and sum(1 for _ in manifest.glob('*.json')) != totals['seen']:
            raise MigrationError('Previously migrated source missing')
    except Exception as exc:
        # No raw storage exceptions, filenames, bucket contents or credentials in logs.
        raise MigrationError(f"Storage incomplete after {totals['saved'] + totals['reused']} "
                             f"verified objects ({type(exc).__name__}). No URL rewrites.") from None
    print(f"Storage: {totals['seen']} listed, {totals['saved']} saved, {totals['reused']} verified")
    return totals


def main():
    parser = argparse.ArgumentParser(description='Migrate Supabase → Local PostgreSQL')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--tables', help='Comma-separated subset of tables')
    selection.add_argument('--profile', choices=('legacy', 'extended'), default='legacy',
                           help='Legacy list by default. Extended also requires appointments and catalog archives.')
    parser.add_argument('--dry-run', action='store_true', help='Preview without inserting')
    parser.add_argument('--storage', action='store_true', help='Also migrate Storage files')
    args = parser.parse_args()

    load_dotenv()
    url = os.getenv('SUPABASE_URL')
    key = os.getenv('SUPABASE_SERVICE_KEY')
    dsn = os.getenv('LOCAL_PG_DSN')
    if not (url and key and dsn):
        parser.error('SUPABASE_URL, SUPABASE_SERVICE_KEY and LOCAL_PG_DSN are required')
    tables = EXTENDED_TABLES if args.profile == 'extended' else ALL_TABLES
    if args.tables is not None:
        tables = [s.strip() for s in args.tables.split(',')]
    if not all(tables) or len(set(tables)) != len(tables):
        parser.error('Empty or duplicate table selection')

    from supabase import create_client
    source = create_client(url, key)
    dest = psycopg2.connect(dsn)
    try:
        total = migrate_tables(source, dest, tables, args.dry_run)
    except MigrationError as exc:
        sys.exit(f'Import stopped. No database changes committed. {exc}')
    finally:
        dest.close()
    if args.dry_run:
        print(f'Dry run: {total} rows read')
    else:
        print(f'Database committed: {total} new rows')
    if args.storage:
        migrate_storage(source, dry_run=args.dry_run)


if __name__ == '__main__':
    main()
