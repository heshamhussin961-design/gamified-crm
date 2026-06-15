#!/usr/bin/env python3
"""
migrate_to_local.py — Migrate data from Supabase to local PostgreSQL.

Usage:
  python scripts/migrate_to_local.py                    # migrate all tables
  python scripts/migrate_to_local.py --tables leads,employees  # specific tables
  python scripts/migrate_to_local.py --dry-run          # preview only
  python scripts/migrate_to_local.py --storage          # also migrate Storage files

Requires:
  - SUPABASE_URL + SUPABASE_SERVICE_KEY in .env (source)
  - LOCAL_PG_DSN in .env (destination, e.g. postgres://alsaeb:pass@localhost:5432/alsaeb)
  - pip install supabase psycopg2-binary
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv

load_dotenv()

import psycopg2
from psycopg2.extras import execute_values

# ─── Config ─────────────────────────────────────────────────────
SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_KEY')
LOCAL_PG_DSN = os.getenv('LOCAL_PG_DSN', 'postgres://alsaeb:alsaeb_secret_2026@localhost:5432/alsaeb')

# Tables to migrate (in dependency order — parents before children)
ALL_TABLES = [
    'employees',
    'teams',
    'team_members',
    'projects',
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
    'organizations',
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
    'owners',
    'listings',
    'offplan_projects',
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
    'ad_campaigns',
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


def migrate_table(supabase_client, pg_conn, table_name, dry_run=False):
    """Fetch all rows from Supabase and insert into local PostgreSQL."""
    print(f'  📥 {table_name}...', end=' ', flush=True)

    # Fetch from Supabase (paginated — max 1000 per request)
    all_rows = []
    offset = 0
    page_size = 1000
    while True:
        resp = supabase_client.table(table_name).select('*').range(offset, offset + page_size - 1).execute()
        batch = resp.data or []
        all_rows.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size

    if not all_rows:
        print('0 rows (empty)')
        return 0

    if dry_run:
        print(f'{len(all_rows)} rows (dry run — skipped)')
        return len(all_rows)

    # Get column names from first row
    columns = list(all_rows[0].keys())

    # Build INSERT statement
    cols_str = ', '.join(f'"{c}"' for c in columns)
    template = '(' + ', '.join(['%s'] * len(columns)) + ')'

    cur = pg_conn.cursor()
    try:
        # Convert rows to tuples, handling JSONB
        values = []
        for row in all_rows:
            vals = []
            for c in columns:
                v = row.get(c)
                if isinstance(v, dict | list):
                    v = json.dumps(v)
                vals.append(v)
            values.append(tuple(vals))

        # Use ON CONFLICT DO NOTHING to make it safe to re-run
        sql = f'INSERT INTO "{table_name}" ({cols_str}) VALUES %s ON CONFLICT DO NOTHING'
        execute_values(cur, sql, values, template=template)
        pg_conn.commit()
        inserted = cur.rowcount
        print(f'{len(all_rows)} fetched, {inserted} inserted')
        return inserted
    except Exception as e:
        pg_conn.rollback()
        print(f'ERROR: {e}')
        return 0
    finally:
        cur.close()


def migrate_storage(supabase_client, dry_run=False):
    """Download files from Supabase Storage and save locally."""
    import storage_local
    storage_local.init_storage()

    print('\n📦 Migrating Storage files...')
    try:
        buckets = supabase_client.storage.list_buckets()
    except Exception as e:
        print(f'  ❌ Failed to list buckets: {e}')
        return

    for bucket in buckets:
        bucket_name = bucket.name if hasattr(bucket, 'name') else bucket.get('name', '')
        print(f'  📁 Bucket: {bucket_name}')
        try:
            files = supabase_client.storage.from_(bucket_name).list()
        except Exception as e:
            print(f'    ❌ Failed to list files: {e}')
            continue

        for f in files:
            fname = f.get('name', '') if isinstance(f, dict) else getattr(f, 'name', '')
            if not fname:
                continue
            print(f'    📄 {fname}', end=' ', flush=True)
            if dry_run:
                print('(dry run)')
                continue
            try:
                data = supabase_client.storage.from_(bucket_name).download(fname)
                storage_local.save_bytes(data, fname, category='documents')
                print('✅')
            except Exception as e:
                print(f'❌ {e}')


def main():
    parser = argparse.ArgumentParser(description='Migrate Supabase → Local PostgreSQL')
    parser.add_argument('--tables', help='Comma-separated table names (default: all)')
    parser.add_argument('--dry-run', action='store_true', help='Preview without inserting')
    parser.add_argument('--storage', action='store_true', help='Also migrate Storage files')
    args = parser.parse_args()

    if not SUPABASE_URL or not SUPABASE_KEY:
        print('❌ SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env')
        sys.exit(1)

    # Source: Supabase
    from supabase import create_client
    source = create_client(SUPABASE_URL, SUPABASE_KEY)

    # Destination: Local PostgreSQL
    print(f'🔌 Connecting to local PostgreSQL: {LOCAL_PG_DSN.split("@")[1] if "@" in LOCAL_PG_DSN else LOCAL_PG_DSN}')
    dest = psycopg2.connect(LOCAL_PG_DSN)

    tables = args.tables.split(',') if args.tables else ALL_TABLES
    mode = '(DRY RUN)' if args.dry_run else ''

    print(f'\n🚀 Migrating {len(tables)} tables {mode}\n')

    total = 0
    for table in tables:
        try:
            n = migrate_table(source, dest, table.strip(), dry_run=args.dry_run)
            total += n
        except Exception as e:
            print(f'  ❌ {table}: {e}')

    print(f'\n✅ Done. Total rows: {total}')

    if args.storage:
        migrate_storage(source, dry_run=args.dry_run)

    dest.close()


if __name__ == '__main__':
    main()
