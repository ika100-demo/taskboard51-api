"""PostgreSQL access: one connection per transaction, lazy idempotent schema, outage mapping."""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import structlog

logger = structlog.get_logger(__name__)

SCHEMA_LOCK_ID = 510002
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID        NOT NULL UNIQUE,
    title      TEXT        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)"""

_DRIVER_SCHEME = re.compile(r"^(?:postgresql|postgres)\+[A-Za-z0-9_]+://")


class DatabaseUnavailableError(Exception):
    """The database cannot be reached, dropped the connection or exceeded the statement timeout."""


class Database:
    """Connects per transaction; a None DSN is resolved from the environment at each connect."""

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def dsn(self) -> str:
        value = self._dsn if self._dsn is not None else os.environ.get("DATABASE_URL", "")
        return _DRIVER_SCHEME.sub("postgresql://", value)

    @contextmanager
    def _connection(self, connect_timeout: int) -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
        """A transaction on a fresh connection, without the schema step."""
        try:
            conn = psycopg.connect(self.dsn(), connect_timeout=connect_timeout)
            try:
                with conn.transaction():
                    conn.execute("SET LOCAL statement_timeout = '3s'")
                    yield conn
            finally:
                conn.close()
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            logger.warning("database_unavailable", error=type(exc).__name__)
            raise DatabaseUnavailableError("database unavailable") from exc

    @contextmanager
    def transaction(
        self, connect_timeout: int = 3
    ) -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
        """Commit on success, roll back on error; outages raise DatabaseUnavailableError."""
        if not self._schema_ready:
            self.ensure_schema(connect_timeout)
        with self._connection(connect_timeout) as conn:
            yield conn

    def ensure_schema(self, connect_timeout: int = 3) -> None:
        """Create the schema once per instance; the advisory lock serialises replicas."""
        with self._schema_lock:
            if self._schema_ready:
                return
            with self._connection(connect_timeout) as conn:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_ID,))
                conn.execute(SCHEMA_SQL)
            self._schema_ready = True

    def ping(self, connect_timeout: int = 2) -> bool:
        try:
            with self.transaction(connect_timeout) as conn:
                conn.execute("SELECT 1")
        except DatabaseUnavailableError:
            return False
        return True
