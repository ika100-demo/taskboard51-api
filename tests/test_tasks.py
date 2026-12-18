"""Acceptance tests for spec 001: create and list in-memory tasks."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient


def _field_named(response: Any, field: str) -> bool:
    detail = response.json()["detail"]
    return any(entry["loc"][-1] == field for entry in detail)


def test_create_task_with_due_date(client: TestClient) -> None:  # AC-001.1
    response = client.post("/tasks", json={"title": "Write report", "due_date": "2027-01-15"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"]
    assert body["title"] == "Write report"
    assert body["due_date"] == "2027-01-15"


def test_create_task_without_due_date_has_unique_id(client: TestClient) -> None:  # AC-001.2
    for title in ("Earlier 1", "Earlier 2", "Earlier 3"):
        assert client.post("/tasks", json={"title": title}).status_code == 201
    response = client.post("/tasks", json={"title": "Call Anna"})
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Call Anna"
    assert body["due_date"] is None
    assert body["id"]
    listed = client.get("/tasks").json()
    ids = [t["id"] for t in listed]
    assert len(ids) == 4
    assert len(set(ids)) == 4
    assert body["id"] in ids


def test_list_returns_tasks_in_creation_order(client: TestClient) -> None:  # AC-001.3
    titles = ("C", "A", "B")
    created = [client.post("/tasks", json={"title": title}).json() for title in titles]
    response = client.get("/tasks")
    assert response.status_code == 200
    listed = response.json()
    assert len(listed) == 3
    for got, want in zip(listed, created, strict=True):
        assert got["id"] == want["id"]
        assert got["title"] == want["title"]
        assert got["due_date"] == want["due_date"]
    assert [t["title"] for t in listed] == list(titles)


def test_list_is_empty_initially(client: TestClient) -> None:  # AC-001.4
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": 42},
        {"title": ["x"]},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "  " + "x" * 201 + "  "},
    ],
)
def test_invalid_title_is_rejected(client: TestClient, payload: dict[str, Any]) -> None:  # AC-001.5
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert _field_named(response, "title")
    assert client.get("/tasks").json() == []


def test_title_is_trimmed_and_limit_is_200_after_trim(client: TestClient) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": "  " + "x" * 200 + "  "})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200


@pytest.mark.parametrize("due_date", ["15.01.2027", "2027-02-30", 42, "", "2027-1-5"])
def test_invalid_due_date_is_rejected(client: TestClient, due_date: Any) -> None:  # AC-001.6
    response = client.post("/tasks", json={"title": "Valid", "due_date": due_date})
    assert response.status_code == 422
    assert _field_named(response, "due_date")
    assert client.get("/tasks").json() == []
