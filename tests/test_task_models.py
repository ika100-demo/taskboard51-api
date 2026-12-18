"""Unit tests for the task models."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from taskboard51_api.tasks.models import TaskCreate


def test_title_is_trimmed() -> None:
    assert TaskCreate(title="  Write report \n").title == "Write report"


def test_title_200_chars_after_trim_is_accepted() -> None:
    assert len(TaskCreate(title=f" {'a' * 200} ").title) == 200


def test_title_201_chars_after_trim_is_rejected() -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title="a" * 201)


@pytest.mark.parametrize("title", ["", "   ", "\t\n"])
def test_empty_or_whitespace_title_is_rejected(title: str) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


@pytest.mark.parametrize("title", [42, None, ["a"], True])
def test_non_string_title_is_rejected(title: Any) -> None:  # noqa: ANN401
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


def test_title_is_required() -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({})


def test_due_date_valid() -> None:
    assert TaskCreate(title="a", due_date="2027-01-15").due_date == date(2027, 1, 15)  # type: ignore[arg-type]


def test_due_date_absent_or_null() -> None:
    assert TaskCreate(title="a").due_date is None
    assert TaskCreate.model_validate({"title": "a", "due_date": None}).due_date is None


@pytest.mark.parametrize("value", ["15.01.2027", "2027-02-30", "20270115", 42, 0])
def test_due_date_invalid_is_rejected(value: Any) -> None:  # noqa: ANN401
    with pytest.raises(ValidationError) as info:
        TaskCreate.model_validate({"title": "a", "due_date": value})
    assert info.value.errors()[0]["loc"] == ("due_date",)


def test_unknown_fields_are_ignored() -> None:
    task = TaskCreate.model_validate({"title": "a", "id": "x", "other": 1})
    assert task.title == "a"
    assert not hasattr(task, "other")
