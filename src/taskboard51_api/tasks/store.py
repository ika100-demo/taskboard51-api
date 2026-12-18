"""PostgreSQL-backed task storage."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import Request

from ..db import Database
from .models import Task


class TaskStore:
    """Stores tasks in the `tasks` table, listed in creation order."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, title: str, due_date: date | None) -> Task:
        """Create a task with a new id and insert it."""
        with self._database.transaction() as conn:
            row = conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) "
                "RETURNING id, title, due_date",
                (uuid.uuid4(), title, due_date),
            ).fetchone()
        if row is None:
            msg = "INSERT ... RETURNING returned no row"
            raise RuntimeError(msg)
        return Task(id=str(row[0]), title=row[1], due_date=row[2])

    def list(self) -> list[Task]:
        """Return all tasks in creation order."""
        with self._database.transaction() as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [Task(id=str(r[0]), title=r[1], due_date=r[2]) for r in rows]

    def clear(self) -> None:
        """Remove all tasks (test seam)."""
        with self._database.transaction() as conn:
            conn.execute("TRUNCATE tasks RESTART IDENTITY")


def get_task_store(request: Request) -> TaskStore:
    """Return the task store of the running application."""
    store: TaskStore = request.app.state.task_store
    return store
