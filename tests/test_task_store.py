"""Unit tests for the PostgreSQL task store."""

from __future__ import annotations

from datetime import date

import pytest

from taskboard51_api.db import Database, DatabaseUnavailableError
from taskboard51_api.tasks.store import TaskStore


@pytest.fixture()
def store(postgres_url: str) -> TaskStore:
    return TaskStore(Database(postgres_url))


def test_add_returns_task_and_lists_in_creation_order(store: TaskStore) -> None:
    created = [store.add(t, None) for t in ("A", "B", "C")]
    assert store.list() == created
    assert [t.title for t in store.list()] == ["A", "B", "C"]


def test_add_keeps_due_date(store: TaskStore) -> None:
    task = store.add("A", date(2027, 1, 15))
    assert task.due_date == date(2027, 1, 15)
    assert store.list()[0].due_date == date(2027, 1, 15)


def test_ids_are_unique_non_empty_strings(store: TaskStore) -> None:
    ids = [store.add("A", None).id for _ in range(20)]
    assert all(isinstance(i, str) and i for i in ids)
    assert len(set(ids)) == 20


def test_clear_empties_store(store: TaskStore) -> None:
    store.add("A", None)
    store.clear()
    assert store.list() == []


def test_two_stores_on_one_database_share_tasks(postgres_url: str) -> None:
    first = TaskStore(Database(postgres_url))
    second = TaskStore(Database(postgres_url))
    created = first.add("A", None)
    assert second.list() == [created]


def test_unreachable_database_raises() -> None:
    store = TaskStore(Database("postgresql://127.0.0.1:1/taskboard"))
    with pytest.raises(DatabaseUnavailableError):
        store.list()
    with pytest.raises(DatabaseUnavailableError):
        store.add("A", None)
