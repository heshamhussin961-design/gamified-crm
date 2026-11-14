"""Lossless storage for superseded DARI snapshots, inside their tenant's ledger.

Latest observations and all Dubai day history remain queryable. Old DARI rows
are kept as a checksummed PostgreSQL COPY payload in the existing RLS-protected
snapshot summary. A temporary-table restore and EXCEPT ALL comparison precede
every replacement, in the same transaction. No source receipts are removed.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import shutil
import uuid

from psycopg2 import sql
import psycopg2
from psycopg2.extras import Json
import market_data as market

KEY = '_storage_archive'
MAX_BYTES = 256 * 1024**2


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def columns(q):
    q.execute('SELECT * FROM market_sales LIMIT 0')
    return [[c.name, c.type_code] for c in q.description]


def decode(payload):
    if payload.get('format') != 'postgres-copy-text-gzip-v1':
        raise ValueError('Unknown market archive format')
    compressed = base64.b64decode(payload['data'], validate=True)
    if checksum(compressed) != payload['compressed_sha256']:
        raise ValueError('Market archive checksum mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or len(raw) != payload['raw_bytes'] or checksum(raw) != payload['raw_sha256']:
        raise ValueError('Market archive data verification failed')
    return raw


def copy_rows(q, org, identity):
    q.execute('SELECT coalesce(sum(pg_column_size(s)),0) FROM market_sales s WHERE organization_id=%s AND snapshot_id=%s', (org, identity))
    if q.fetchone()[0] > MAX_BYTES:
        raise ValueError('Market snapshot exceeds archive work limit')
    output = io.BytesIO()
    query = q.mogrify('COPY (SELECT * FROM market_sales WHERE organization_id=%s AND snapshot_id=%s ORDER BY row_no) TO STDOUT', (org, identity))
    q.copy_expert(query.decode(), output)
    raw = output.getvalue()
    if len(raw) > MAX_BYTES:
        raise ValueError('Market snapshot exceeds archive work limit')
    return raw


def restored_table(q, payload, org, identity):
    if columns(q) != payload['columns']:
        raise ValueError('Market archive schema differs; explicit migration required')
    table = sql.Identifier('market_restore_' + uuid.uuid4().hex)
    q.execute(sql.SQL('CREATE TEMP TABLE {} (LIKE market_sales INCLUDING CONSTRAINTS) ON COMMIT DROP').format(table))
    q.copy_expert(sql.SQL('COPY {} FROM STDIN').format(table).as_string(q), io.BytesIO(decode(payload)))
    q.execute(sql.SQL('SELECT count(*),count(*) FILTER (WHERE organization_id<>%s OR snapshot_id<>%s) FROM {}').format(table), (org, identity))
    count, wrong_scope = q.fetchone()
    if count != payload['rows'] or wrong_scope:
        raise ValueError('Market archive count or company mismatch')
    q.execute(sql.SQL('SELECT count(*) FROM (SELECT row_no FROM {} GROUP BY row_no HAVING count(*)>1) duplicates').format(table))
    if q.fetchone()[0]:
        raise ValueError('Duplicate row identities in market archive')
    return table


def equivalent(q, table, org, identity):
    q.execute(sql.SQL('''SELECT EXISTS(
        SELECT * FROM market_sales WHERE organization_id=%s AND snapshot_id=%s EXCEPT ALL SELECT * FROM {table}
        ) OR EXISTS(
        SELECT * FROM {table} EXCEPT ALL SELECT * FROM market_sales WHERE organization_id=%s AND snapshot_id=%s
        )''').format(table=table), (org, identity, org, identity))
    if q.fetchone()[0]:
        raise ValueError('Restored market rows differ from original rows')


def compact_snapshot(org, identity, apply):
    # One atomic transaction per snapshot bounds temporary disk and WAL usage;
    # interrupted multi-snapshot maintenance resumes already-verified progress.
    with market.connection() as conn, conn.cursor() as q:
        q.execute('SET LOCAL lock_timeout=%s', ('10s',))
        q.execute('SET LOCAL statement_timeout=%s', ('240s',))
        q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('market:'+org+':dari',))
        q.execute("SELECT record_count FROM market_snapshots WHERE organization_id=%s AND id=%s AND source='dari' AND NOT summary ? %s AND id NOT IN ("+market.ACTIVE+") FOR UPDATE", (org, identity, KEY, org))
        row=q.fetchone()
        if not row:
            return None
        count=row[0]
        raw = copy_rows(q, org, identity)
        if not raw or raw.count(b'\n') != count:
            raise ValueError('Snapshot row count changed; history retained')
        packed = gzip.compress(raw, compresslevel=6, mtime=0)
        if len(packed) >= len(raw):
            return None
        payload = dict(format='postgres-copy-text-gzip-v1', columns=columns(q), rows=count,
                       raw_bytes=len(raw), raw_sha256=checksum(raw), compressed_bytes=len(packed),
                       compressed_sha256=checksum(packed), data=base64.b64encode(packed).decode())
        table = restored_table(q, payload, org, identity)
        equivalent(q, table, org, identity)
        if apply:
            q.execute('UPDATE market_snapshots SET summary=summary || %s WHERE organization_id=%s AND id=%s', (Json({KEY:payload}), org, identity))
            # Verify the payload actually persisted before replacing rows.
            q.execute('SELECT summary->%s FROM market_snapshots WHERE organization_id=%s AND id=%s', (KEY, org, identity))
            if decode(q.fetchone()[0]) != raw:
                raise ValueError('Persisted archive differs; history retained')
            q.execute('DELETE FROM market_sales WHERE organization_id=%s AND snapshot_id=%s', (org, identity))
            if q.rowcount != count:
                raise ValueError('Archive replacement count mismatch')
        q.execute(sql.SQL('DROP TABLE {}').format(table))
        receipt=dict(snapshot=identity, rows=count, raw_bytes=len(raw), compressed_bytes=len(packed), restored_and_compared=True)
        if not apply:
            conn.rollback()
    return receipt


def compact(org, apply=False):
    org=str(uuid.UUID(str(org)))
    with market.connection() as conn,conn.cursor() as q:
        q.execute("SELECT id FROM market_snapshots WHERE organization_id=%s AND source='dari' AND NOT summary ? %s AND id NOT IN ("+market.ACTIVE+") ORDER BY captured_at,id", (org, KEY, org))
        identities=[str(row[0]) for row in q.fetchall()]
    receipts=[]
    for identity in identities:
        receipt=compact_snapshot(org,identity,apply)
        if receipt:
            receipts.append(receipt)
    return dict(applied=apply,snapshots=receipts)


def restore(org, identity, apply=False):
    org, identity = str(uuid.UUID(str(org))), str(uuid.UUID(str(identity)))
    with market.connection() as conn, conn.cursor() as q:
        q.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('market:'+org+':dari',))
        q.execute("SELECT summary->%s FROM market_snapshots WHERE organization_id=%s AND id=%s AND source='dari' FOR UPDATE", (KEY, org, identity))
        result = q.fetchone()
        if not result or not result[0]:
            raise ValueError('No archive for this company snapshot')
        payload = result[0]
        table = restored_table(q, payload, org, identity)
        q.execute('SELECT count(*) FROM market_sales WHERE organization_id=%s AND snapshot_id=%s', (org, identity))
        if q.fetchone()[0]:
            raise ValueError('Snapshot already has live rows; no overwrite allowed')
        if apply:
            q.execute(sql.SQL('INSERT INTO market_sales SELECT * FROM {}').format(table))
            equivalent(q, table, org, identity)
            q.execute('UPDATE market_snapshots SET summary=summary-%s WHERE organization_id=%s AND id=%s', (KEY, org, identity))
        else:
            conn.rollback()
    return dict(applied=apply, snapshot=identity, rows=payload['rows'], restore_verified=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--organization', required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--restore')
    args=parser.parse_args()
    if shutil.disk_usage('/tmp').free < 8*1024**3 + 300*1024**2:
        raise RuntimeError('storage_low')
    result = restore(args.organization, args.restore, args.apply) if args.restore else compact(args.organization, args.apply)
    print(json.dumps(result), flush=True)
    if args.apply:
        # Reuse freed table/index pages on the next daily import. This is normal
        # VACUUM, not VACUUM FULL: no table rewrite or exclusive table lock.
        conn=psycopg2.connect(os.environ['LOCAL_PG_DSN'], connect_timeout=8)
        try:
            conn.autocommit=True
            with conn.cursor() as q:
                q.execute("SET statement_timeout='240s'")
                q.execute("SET maintenance_work_mem='16MB'")
                # Docker's default /dev/shm can be 64 MiB. Parallel VACUUM
                # requests more shared memory even when the disk has space.
                q.execute('VACUUM (ANALYZE, PARALLEL 0) market_sales')
                q.execute('VACUUM (ANALYZE, PARALLEL 0) market_snapshots')
        finally:
            conn.close()
        print(json.dumps({'maintenance_completed': True}), flush=True)


if __name__ == '__main__':
    main()
