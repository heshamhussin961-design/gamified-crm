# Al Saeb real estate database restore check

Run `bash scripts/restore_test.sh` monthly on a trusted Linux verification host with Docker, Bash, gzip, util-linux and the existing local `postgres:16-alpine` image. Only use trusted database backups. Plan for up to 2.5 GiB of RAM and one CPU. The script does not fetch an image.

The checker selects the newest regular `db_*.sql.gz` file by modification time under `/var/backups/alsaeb`. It checks the backup lock when present, warns about backups older than 48 hours and fails if the newest archive is corrupt. It never falls back to an older file.

For an already downloaded and decrypted offsite copy, point `BACKUP_DIR` to a separate private directory containing only that file. Verify the download against an independently recorded checksum before running the check.

```bash
BACKUP_DIR=/path/to/private-copy bash scripts/restore_test.sh
```

## What the result means

- The checker reads through gzip and checks for the [PostgreSQL 16 cluster dump completion marker](https://github.com/postgres/postgres/blob/REL_16_STABLE/src/bin/pg_dump/pg_dumpall.c#L605).
- The disposable instance starts with the same bootstrap role name (`alsaeb`) as the original PostgreSQL 16 cluster so grants with `GRANTED BY alsaeb` retain their grantor. The checker requires exactly one `CREATE ROLE alsaeb;` in the cluster header and omits that statement during replay because initdb already created the role. It preserves role attributes, memberships and all database data. SQL errors remain fatal and the source archive is unchanged.
- The disposable PostgreSQL instance has a private Unix socket, no network, a read-only root filesystem and a 2 GiB temporary data filesystem. Docker removes the instance on exit. No connection to the production database is used.
- The restored database defaults to `alsaeb`. `PROD_DB` selects a database **inside the disposable cluster**. For this populated real estate database the checker requires rows in `leads`, `employees` and `schema_migrations`. It also queries `actions_log` and `chat_messages`, which may be empty.
- Exit code zero confirms these checks on the selected database archive. Record the filename, timestamp and counts. Verify file uploads independently. A local test cannot establish that an offsite copy was transferred or that live counts match the backup.
- A nonzero exit can reflect missing tools, insufficient temporary memory, a busy backup, an invalid archive or a SQL failure. Keep all existing backups intact. Investigate the failure in an isolated environment. Never pipe a cluster dump into the production container.

To test the checker without Docker or customer data, run `python -m pytest -q tests/test_restore_check.py`. The tests exercise Bash and gzip with synthetic data and stand-ins for Docker and PostgreSQL.
