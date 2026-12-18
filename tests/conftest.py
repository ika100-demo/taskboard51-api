"""Shared pytest fixtures."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard51_api.main import app


@pytest.fixture(autouse=True)
def _empty_task_store() -> None:
    """Start every test with an empty task list (module is built by spec 001)."""
    try:
        store = importlib.import_module("taskboard51_api.tasks.store")
    except ModuleNotFoundError as exc:
        if exc.name not in {"taskboard51_api.tasks", "taskboard51_api.tasks.store"}:
            raise
        return
    store.get_task_store().clear()


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """TEST_DATABASE_URL if set, else a throwaway PostgreSQL container."""
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        yield explicit
        return
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver=None) as container:
        yield container.get_connection_url()


@pytest.fixture()
def _database(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point DATABASE_URL at the test database, schema ensured, `tasks` empty."""
    from taskboard51_api.db import Database

    monkeypatch.setenv("DATABASE_URL", postgres_url)
    database = Database(postgres_url)
    database.ensure_schema()
    with database.transaction() as conn:
        conn.execute("TRUNCATE tasks RESTART IDENTITY")
    return postgres_url


@pytest.fixture()
def app_client(postgres_url: str, _database: str) -> Callable[..., TestClient]:
    """Factory for a TestClient over a fresh create_app(url): another or restarted instance."""

    def make(database_url: str | None = None) -> TestClient:
        from taskboard51_api.main import create_app

        return TestClient(create_app(database_url or postgres_url))

    return make


@pytest.fixture()
def db_proxy(postgres_url: str) -> Iterator[Any]:
    """An OutageProxy in front of the test database; cut() / restore() simulate an outage."""
    from scripts.outage_proxy import OutageProxy

    with OutageProxy.for_url(postgres_url) as proxy:
        yield proxy


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)
