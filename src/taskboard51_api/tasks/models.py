"""Request and response models for tasks."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, StrictStr, field_validator

TITLE_MAX_LENGTH = 200
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    """Body of ``POST /tasks``; unknown fields are ignored."""

    title: StrictStr
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def _trim_title(cls, value: str) -> str:
        trimmed = value.strip()
        if not 1 <= len(trimmed) <= TITLE_MAX_LENGTH:
            msg = f"title must hold 1 to {TITLE_MAX_LENGTH} characters"
            raise ValueError(msg)
        return trimmed

    @field_validator("due_date", mode="before")
    @classmethod
    def _parse_due_date(cls, value: Any) -> date | None:  # noqa: ANN401
        if value is None:
            return None
        if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
            msg = "due_date must be a date in the form YYYY-MM-DD"
            raise ValueError(msg)
        return date.fromisoformat(value)


class Task(BaseModel):
    """A recorded task."""

    id: str
    title: str
    due_date: date | None
