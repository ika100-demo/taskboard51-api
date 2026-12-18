"""Process-local, thread-safe task storage."""

from __future__ import annotations

import threading
import uuid
from datetime import date

from .models import Task


class TaskStore:
    """Holds tasks in memory in creation order."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: list[Task] = []

    def add(self, title: str, due_date: date | None) -> Task:
        """Create a task with a new id and append it."""
        task = Task(id=str(uuid.uuid4()), title=title, due_date=due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        """Return a copy of all tasks in creation order."""
        with self._lock:
            return list(self._tasks)

    def clear(self) -> None:
        """Remove all tasks (test seam)."""
        with self._lock:
            self._tasks.clear()


_store = TaskStore()


def get_task_store() -> TaskStore:
    """Return the process-wide task store."""
    return _store
