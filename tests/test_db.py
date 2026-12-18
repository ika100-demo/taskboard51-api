"""Database module: schema, ping, outage mapping, timeouts, rollback, DSN normalisation."""

from __future__ import annotations

import time
import uuid
from typing import Any

import pytest

from taskboard51_api.db import Database, DatabaseUnavailableError

UNREACHABLE = "postgresql://127.0.0.1:1/taskboard"


def _count(db: Database) -> int:
    with db.transaction() as conn:
        row = conn.execute("SELECT count(*) FROM tasks").fetchone()
    assert row is not None
    return int(row[0])


def test_schema_created_twice_without_error(postgres_url: str) -> None:
    Database(postgres_url).ensure_schema()
    Database(postgres_url).ensure_schema()
    db = Database(postgres_url)
    db.ensure_schema()
    db.ensure_schema()


def test_ping_true_when_reachable(postgres_url: str) -> None:
    assert Database(postgres_url).ping() is True


def test_ping_false_when_unreachable() -> None:
    start = time.monotonic()
    assert Database(UNREACHABLE).ping() is False
    assert time.monotonic() - start < 3.5


def test_transaction_raises_when_unreachable() -> None:
    with pytest.raises(DatabaseUnavailableError), Database(UNREACHABLE).transaction():
        pass


def test_transaction_through_outage_proxy(postgres_url: str, db_proxy: Any) -> None:
    db = Database(db_proxy.url)
    with db.transaction() as conn:
        conn.execute("SELECT 1")
    db_proxy.cut()
    with pytest.raises(DatabaseUnavailableError), db.transaction():
        pass
    assert db.ping() is False
    db_proxy.restore()
    with db.transaction() as conn:
        conn.execute("SELECT 1")
    assert db.ping() is True


def test_cut_during_open_transaction_maps_to_unavailable(postgres_url: str, db_proxy: Any) -> None:
    db = Database(db_proxy.url)
    with pytest.raises(DatabaseUnavailableError), db.transaction() as conn:
        db_proxy.cut()
        conn.execute("SELECT 1")


def test_statement_timeout_maps_to_unavailable(postgres_url: str) -> None:
    db = Database(postgres_url)
    start = time.monotonic()
    with pytest.raises(DatabaseUnavailableError), db.transaction() as conn:
        conn.execute("SELECT pg_sleep(4)")
    assert time.monotonic() - start < 3.9


def test_exception_rolls_back_insert(postgres_url: str, _database: str) -> None:
    db = Database(postgres_url)
    before = _count(db)
    with pytest.raises(RuntimeError), db.transaction() as conn:
        conn.execute("INSERT INTO tasks (id, title) VALUES (%s, %s)", (uuid.uuid4(), "rolled"))
        raise RuntimeError("boom")
    assert _count(db) == before


def test_commit_on_success(postgres_url: str, _database: str) -> None:
    db = Database(postgres_url)
    with db.transaction() as conn:
        conn.execute("INSERT INTO tasks (id, title) VALUES (%s, %s)", (uuid.uuid4(), "kept"))
    assert _count(db) == 1


@pytest.mark.parametrize(
    "scheme", ["postgresql+psycopg", "postgres+psycopg2", "postgresql+asyncpg"]
)
def test_dsn_driver_scheme_is_normalised(scheme: str) -> None:
    assert Database(f"{scheme}://host:5432/db").dsn() == "postgresql://host:5432/db"


def test_dsn_plain_urls_are_unchanged() -> None:
    assert Database("postgresql://host/db").dsn() == "postgresql://host/db"
    assert Database("postgres://host/db").dsn() == "postgres://host/db"


def test_dsn_resolved_from_env_at_each_call(monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.dsn() == ""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://h/one")
    assert db.dsn() == "postgresql://h/one"
    monkeypatch.setenv("DATABASE_URL", "postgresql://h/two")
    assert db.dsn() == "postgresql://h/two"


def test_explicit_dsn_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://h/env")
    assert Database("postgresql://h/explicit").dsn() == "postgresql://h/explicit"
