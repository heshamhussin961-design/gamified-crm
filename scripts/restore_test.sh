#!/usr/bin/env bash
# Monthly verification of the local pg_dumpall backup. See docs/RESTORE_CHECK.md.
# A cluster dump creates roles/databases and reconnects. A throwaway DB in the
# live cluster cannot isolate it. All SQL here runs inside one disposable cluster.
set -euo pipefail
umask 077
BACKUP_DIR="${BACKUP_DIR:-/var/backups/alsaeb}"
PROD_DB="${PROD_DB:-alsaeb}"

fail() { printf 'Restore check failed: %s\n' "$1" >&2; exit 1; }
[[ $PROD_DB =~ ^[a-zA-Z_][a-zA-Z_0-9]*$ ]] || fail 'Invalid database name'

# scripts/backup.sh holds this lock until rotation finishes. Never create a
# file in the backup directory (a copied or extracted dump may have no lock).
if [[ -e $BACKUP_DIR/backup.lock ]]; then
    exec 9< "$BACKUP_DIR/backup.lock"
    flock -sn 9 || fail 'Backup in progress; retry after it finishes'
fi
latest=''
for file in "$BACKUP_DIR"/db_*.sql.gz; do
    [[ -f $file && ! -L $file ]] || continue
    if [[ -z $latest || $file -nt $latest ]]; then latest=$file; fi
done
[[ -n $latest ]] || fail "No database backup in $BACKUP_DIR"
# Pin both streams before releasing the lock. Rotation can now proceed
# during the test and cannot swap in another pathname for the replay.
exec 7< "$latest" 8< "$latest"
age_hours=$(( ($(date +%s) - $(stat -c%Y -- "$latest")) / 3600 ))
exec 9<&-
printf 'Checking %s (%s hours old)\n' "$(basename -- "$latest")" "$age_hours"
if (( age_hours > 48 )); then
    echo 'WARNING: newest backup is more than 48 hours old' >&2
fi

# pg_dumpall can fail while gzip still closes a valid compressed file. Read
# through EOF to check its CRC and require the cluster completion marker.
if ! gzip -cd <&7 | tail -n 12 | grep -Fx -- '-- PostgreSQL database cluster dump complete' >/dev/null; then
    fail 'Corrupt or incomplete pg_dumpall archive'
fi

# The database files, WAL and Unix socket stay inside tmpfs. No container
# name, production connection details, writable host mounts or published ports.
# pg_dumpall on this cluster uses the original bootstrap superuser as GRANTED BY.
# initdb already created that role. Omit just its CREATE in the cluster header,
# retaining role attributes, grants and the complete database stream byte for byte.
restore_stream() {
    local line seen=0
    while IFS= read -r line; do
        if [[ $line == 'CREATE ROLE alsaeb;' ]]; then
            (( seen == 0 )) || return 1
            seen=1
            continue
        fi
        printf '%s\n' "$line"
        if [[ $line == '\connect '* || $line == 'CREATE DATABASE '* ]]; then
            (( seen == 1 )) || return 1
            cat
            return
        fi
    done
    return 1
}

check=$(cat <<'CHECK'
set -eu
export PGDATA=/tmp/restore-data PGHOST=/tmp PGUSER=alsaeb
initdb -D "$PGDATA" -U "$PGUSER" --auth-local=trust --auth-host=reject </dev/null >/dev/null
pg_ctl -D "$PGDATA" -o "-c listen_addresses= -c unix_socket_directories=/tmp" \
    -l /dev/null -w start </dev/null >/dev/null
# Do not expose a failed COPY line, a role password or SQL in cron logs.
psql -X -q -v ON_ERROR_STOP=1 -d postgres -f - >/dev/null 2>&1 || {
    echo "The cluster SQL import failed." >&2
    exit 1
}
psql -X -qAt -v ON_ERROR_STOP=1 -d "$1" -c "
    SELECT (SELECT count(*) FROM pg_tables WHERE schemaname='public'),
           (SELECT count(*) FROM public.leads),
           (SELECT count(*) FROM public.employees),
           (SELECT count(*) FROM public.actions_log),
           (SELECT count(*) FROM public.chat_messages),
           (SELECT count(*) FROM public.schema_migrations);"
CHECK
)

counts=$(gzip -cd <&8 | restore_stream | docker run --rm -i --pull=never \
    --network=none --user=postgres --read-only --log-driver=none \
    --tmpfs /tmp:rw,nosuid,nodev,noexec,size=2g,mode=1777 \
    --memory=2560m --memory-swap=2560m --cpus=1 \
    --entrypoint=sh postgres:16-alpine -c "$check" restore "$PROD_DB") \
    || fail 'Isolated restore or archive read failed'
[[ $counts =~ ^[0-9]+(\|[0-9]+){5}$ ]] || fail 'Missing database counts'
IFS='|' read -r tables leads employees actions chats migrations <<< "$counts"
printf 'Tables=%s leads=%s employees=%s actions=%s chats=%s migrations=%s\n' \
    "$tables" "$leads" "$employees" "$actions" "$chats" "$migrations"
# The live real estate dataset has leads, employees and migrations. Activity
# and chat logs can legitimately expire between daily backups.
(( tables > 0 && leads > 0 && employees > 0 && migrations > 0 )) \
    || fail 'The populated real estate database was not recovered'
echo 'Local database restore check passed.'
