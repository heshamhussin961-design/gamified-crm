"""
مشغّل المايجريشن (`scripts/migrate.py`).

الأداة دي بتلمس القاعدة على الإنتاج، فمنطقها لازم يبقى مغطّى.
الاختبارات دي بتستخدم اتصال مزيّف — مفيش Postgres، ومفيش شبكة.

أهم حاجة بتتأكد منها: **ملف اتعدّل بعد ما اتطبّق لازم يوقّف
التشغيل**. من غير ده الأداة بتدّي إحساس أمان كاذب — بتقول
«مفيش حاجة مستنّية» وهي مش عارفة إن الملف اللي اتطبّق مبقاش
هو نفس الملف اللي في المجلد.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))

import migrate  # noqa: E402


class FakeCursor:
    """كرسر مزيّف بيسجّل الاستعلامات وبيرجّع صفوف متحكَّم فيها."""

    def __init__(self, rows=None, fail_on=None):
        self.rows = rows or []
        self.executed = []
        self.fail_on = fail_on

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError('syntax error at or near "OOPS"')
        if 'INSERT INTO schema_migrations' in sql and params:
            self.rows.append((params[0], params[1]))

    def fetchall(self):
        return list(self.rows)


class FakeConn:
    def __init__(self, cur):
        self._cur = cur
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


@pytest.fixture
def tmp_migrations(tmp_path, monkeypatch):
    d = tmp_path / 'migrations'
    d.mkdir()
    monkeypatch.setattr(migrate, 'MIGRATIONS_DIR', str(d))
    return d


def _write(d, name, body='SELECT 1;'):
    (d / name).write_text(body, encoding='utf-8')
    return name


# ── الاكتشاف والترتيب ──

def test_dated_files_run_before_undated_ones(tmp_migrations):
    _write(tmp_migrations, 'zzz_legacy.sql')
    _write(tmp_migrations, 'aaa_legacy.sql')
    _write(tmp_migrations, '2026_01_01_first.sql')
    _write(tmp_migrations, '2026_12_31_last.sql')
    assert migrate.discover() == [
        '2026_01_01_first.sql', '2026_12_31_last.sql',
        'aaa_legacy.sql', 'zzz_legacy.sql']


def test_helper_scripts_are_never_applied(tmp_migrations):
    _write(tmp_migrations, 'verify_schema.sql')
    _write(tmp_migrations, 'schema_repair.sql')
    _write(tmp_migrations, 'wa_investigation.sql')
    _write(tmp_migrations, '2026_01_01_real.sql')
    assert migrate.discover() == ['2026_01_01_real.sql']


def test_non_sql_files_are_ignored(tmp_migrations):
    _write(tmp_migrations, 'notes.md')
    _write(tmp_migrations, '2026_01_01_real.sql')
    assert migrate.discover() == ['2026_01_01_real.sql']


# ── التطبيق ──

def test_pending_files_are_applied_and_recorded(tmp_migrations):
    _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    _write(tmp_migrations, '2026_01_02_b.sql', 'CREATE TABLE b();')
    cur = FakeCursor()
    conn = FakeConn(cur)
    assert migrate.cmd_apply(conn) == 0
    ran = [s for s, _ in cur.executed]
    assert 'CREATE TABLE a();' in ran
    assert 'CREATE TABLE b();' in ran
    recorded = [p[0] for s, p in cur.executed
                if 'INSERT INTO schema_migrations' in s and p]
    assert recorded == ['2026_01_01_a.sql', '2026_01_02_b.sql']


def test_already_applied_files_are_not_rerun(tmp_migrations):
    name = _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    checksum = migrate._checksum(str(tmp_migrations / name))
    cur = FakeCursor(rows=[(name, checksum)])
    assert migrate.cmd_apply(FakeConn(cur)) == 0
    assert 'CREATE TABLE a();' not in [s for s, _ in cur.executed]


def test_dry_run_executes_nothing(tmp_migrations):
    _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    cur = FakeCursor()
    assert migrate.cmd_apply(FakeConn(cur), dry_run=True) == 0
    assert 'CREATE TABLE a();' not in [s for s, _ in cur.executed]


def test_failure_rolls_back_and_stops(tmp_migrations):
    _write(tmp_migrations, '2026_01_01_ok.sql', 'CREATE TABLE ok();')
    _write(tmp_migrations, '2026_01_02_bad.sql', 'OOPS not sql;')
    _write(tmp_migrations, '2026_01_03_never.sql', 'CREATE TABLE never();')
    cur = FakeCursor(fail_on='OOPS')
    conn = FakeConn(cur)
    assert migrate.cmd_apply(conn) == 1
    assert conn.rollbacks == 1
    # الملف اللي بعد الفاشل مااتلمسش
    assert 'CREATE TABLE never();' not in [s for s, _ in cur.executed]


# ── البصمة: أهم حارس في الأداة ──

def test_edited_migration_blocks_the_run(tmp_migrations):
    name = _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    cur = FakeCursor(rows=[(name, 'بصمة-قديمة-مش-مطابقة')])
    assert migrate.cmd_apply(FakeConn(cur)) == 1


def test_edited_migration_shows_up_in_status(tmp_migrations):
    name = _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    cur = FakeCursor(rows=[(name, 'بصمة-قديمة')])
    assert migrate.cmd_status(FakeConn(cur)) == 1


def test_unchanged_file_passes_the_checksum_gate(tmp_migrations):
    """إثبات إن الحارس مش بيرفض كل حاجة."""
    name = _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    checksum = migrate._checksum(str(tmp_migrations / name))
    cur = FakeCursor(rows=[(name, checksum)])
    assert migrate.cmd_apply(FakeConn(cur)) == 0


# ── الخط الأساسي ──

def test_baseline_records_everything_without_running_it(tmp_migrations):
    _write(tmp_migrations, '2026_01_01_a.sql', 'CREATE TABLE a();')
    _write(tmp_migrations, '2026_01_02_b.sql', 'CREATE TABLE b();')
    cur = FakeCursor()
    assert migrate.cmd_baseline(FakeConn(cur)) == 0
    ran = [s for s, _ in cur.executed]
    assert 'CREATE TABLE a();' not in ran
    assert 'CREATE TABLE b();' not in ran
    recorded = [p[0] for s, p in cur.executed
                if 'INSERT INTO schema_migrations' in s and p]
    assert recorded == ['2026_01_01_a.sql', '2026_01_02_b.sql']


def test_apply_after_baseline_runs_only_the_new_file(tmp_migrations):
    """الحالة الحقيقية: سيرفر شغّال، بعدين ملف جديد."""
    old = _write(tmp_migrations, '2026_01_01_old.sql', 'CREATE TABLE old();')
    cur = FakeCursor()
    migrate.cmd_baseline(FakeConn(cur))
    _write(tmp_migrations, '2026_09_08_new.sql', 'CREATE TABLE fresh();')
    assert migrate.cmd_apply(FakeConn(cur)) == 0
    ran = [s for s, _ in cur.executed]
    assert 'CREATE TABLE fresh();' in ran
    assert 'CREATE TABLE old();' not in ran
    assert old  # الملف القديم فضل متسجّل


# ── المجلد الحقيقي ──

def test_real_migrations_folder_is_discoverable():
    files = migrate.discover()
    assert len(files) > 30
    assert all(f.endswith('.sql') for f in files)
    assert not (set(files) & migrate.SKIP)


def test_sql_wrapper_is_not_allowed_to_commit_before_ledger(tmp_migrations):
    body = """-- legacy file
/* a /* nested */ comment */
bEgIn;
DO $code$
BEGIN
  RAISE NOTICE 'COMMIT; and BEGIN; inside a body';
END;
$code$;
SELECT 'not a statement; COMMIT;', "BEGIN;";
/* COMMIT; */
COMMIT; -- caller owns the transaction
"""
    name = _write(tmp_migrations, 'wrapped.sql', body)
    checksum = migrate._checksum(tmp_migrations / name)
    cur = FakeCursor()
    assert migrate.cmd_apply(FakeConn(cur)) == 0
    sql, = (s for s, _ in cur.executed if '$code$' in s)
    assert sql == body.replace('bEgIn;', '').replace('COMMIT; -- caller', ' -- caller')
    assert cur.rows == [(name, checksum)] and migrate._checksum(tmp_migrations / name) == checksum


@pytest.mark.parametrize('body', [
    'BEGIN; SELECT 1;', 'COMMIT;', 'BEGIN; SELECT 1; ROLLBACK;',
    'BEGIN; COMMIT; BEGIN; COMMIT;', 'SELECT 1; END;',
    'BEGIN; COMMIT AND CHAIN;', 'START TRANSACTION; SELECT 1; COMMIT;',
    'SELECT 1; PREPARE TRANSACTION $$name$$;', 'BEGIN; COMMIT; ABORT',
    '/* unterminated', 'DO $a$ bad body', "SELECT 'unterminated",
])
def test_unsupported_transaction_layout_stops_before_file_execution(tmp_migrations, body):
    _write(tmp_migrations, 'unsafe.sql', body)
    cur = FakeCursor()
    conn = FakeConn(cur)
    assert migrate.cmd_apply(conn) == 1
    assert not cur.rows and conn.rollbacks == 1
    assert len(cur.executed) == 2  # Ensure the ledger and read its contents only.


def test_single_wrapper_keeps_following_legacy_statements_in_transaction(tmp_migrations):
    # Four historical migrations append additional SQL after their single wrapper.
    body = 'BEGIN; SELECT 1; COMMIT; CREATE TABLE extra(id int);'
    _write(tmp_migrations, 'wrapped.sql', body)
    cur = FakeCursor(fail_on='INSERT INTO schema_migrations')
    conn = FakeConn(cur)
    assert migrate.cmd_apply(conn) == 1
    assert cur.executed[-2][0].strip() == 'SELECT 1;  CREATE TABLE extra(id int);'
    assert conn.rollbacks == 1 and not cur.rows


def test_existing_migrations_pass_wrapper_validation():
    from pathlib import Path

    path = Path(migrate.MIGRATIONS_DIR)
    for name in migrate.discover():
        sql = (path / name).read_text(encoding='utf-8-sig')
        body = migrate._migration_sql(sql)
        assert body.strip() and migrate._migration_sql(body) == body


def test_no_autocommit_on_apply(tmp_migrations):
    _write(tmp_migrations, 'file.sql', 'CREATE TABLE protected(id int);')
    cur = FakeCursor()
    conn = FakeConn(cur)
    conn.autocommit = True
    assert migrate.cmd_apply(conn) == 1
    assert not cur.executed
