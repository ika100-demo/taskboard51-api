"""Unit tests for the in-memory task store."""

from __future__ import annotations

from datetime import date

from taskboard51_api.tasks.store import TaskStore, get_task_store


def test_add_returns_task_and_lists_in_creation_order() -> None:
    store = TaskStore()
    created = [store.add(t, None) for t in ("A", "B", "C")]
    assert store.list() == created
    assert [t.title for t in store.list()] == ["A", "B", "C"]


def test_add_keeps_due_date() -> None:
    task = TaskStore().add("A", date(2027, 1, 15))
    assert task.due_date == date(2027, 1, 15)


def test_ids_are_unique_non_empty_strings() -> None:
    store = TaskStore()
    ids = [store.add("A", None).id for _ in range(20)]
    assert all(isinstance(i, str) and i for i in ids)
    assert len(set(ids)) == 20


def test_list_returns_a_copy() -> None:
    store = TaskStore()
    store.add("A", None)
    store.list().clear()
    assert len(store.list()) == 1


def test_clear_empties_store() -> None:
    store = TaskStore()
    store.add("A", None)
    store.clear()
    assert store.list() == []


def test_get_task_store_is_a_singleton() -> None:
    assert get_task_store() is get_task_store()
