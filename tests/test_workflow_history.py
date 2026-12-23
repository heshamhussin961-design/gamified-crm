"""Run the read-only workflow summary statements with synthetic data and DB-API parameters."""
import sqlite3
from contextlib import contextmanager

import pytest

import company_workflow_store as store


@pytest.fixture
def jobs(monkeypatch):
    sql = sqlite3.connect(':memory:')
    sql.row_factory = sqlite3.Row
    sql.executescript("""
        CREATE TABLE employees (id, role, organization_id, is_active);
        INSERT INTO employees VALUES ('a','admin','o',1), ('b','manager','o',1), ('z','owner','other',1);
        CREATE TABLE company_agent_workflows (id, organization_id, created_by, instruction,
            status, cost_usd, budget_usd, error, created_at, updated_at);
        CREATE TABLE company_agent_steps (organization_id, workflow_id, status);
        INSERT INTO company_agent_steps VALUES ('o',0,'waiting'), ('o',0,'done'), ('other',0,'waiting');
    """)
    sql.executemany("INSERT INTO company_agent_workflows VALUES (?,?,?,?,?,0,0,NULL,?,?)", [
        (i, 'other' if i == 60 else 'o', 'a' if i == 0 else 'b', 'test',
         'blocked' if i in (0, 60) else 'needs_review' if i == 1 else 'succeeded', i, i)
        for i in range(61)
    ])

    class Cursor:
        def execute(self, query, args):
            self.cursor = sql.execute(query.replace('%s', '?'), args)
        def fetchone(self):
            return self.cursor.fetchone()
        def fetchall(self):
            return self.cursor.fetchall()

    class Connection:
        @contextmanager
        def cursor(self, **kwargs):
            yield Cursor()

    @contextmanager
    def connect():
        yield Connection()

    monkeypatch.setattr(store, 'connection', connect)
    yield
    sql.close()


def test_history_finds_old_review_items_and_preserves_recent_listing(jobs):
    recent = store.listing('o', 'a')
    assert len(recent) == 50 and recent[0]['id'] == 59
    first = store.listing('o', 'a', history=True)
    assert [item['id'] for item in first[:2]] == [1, 0]
    assert first[1]['waiting_steps'] == 1
    assert len(first) == 50
    second = store.listing('o', 'a', history=True, offset=50)
    assert len(second) == 10
    assert {item['id'] for item in first + second} == set(range(60))


def test_history_keeps_role_and_organization_boundaries(jobs):
    records = store.listing('o', 'b', history=True)
    assert records[0]['id'] == 1
    assert all(row['created_by'] == 'b' and row['id'] != 60 for row in records)
    with pytest.raises(store.WorkflowError):
        store.listing('o', 'z', history=True)
