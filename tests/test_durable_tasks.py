"""Acceptance tests for spec 002: tasks stored durably in PostgreSQL."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

AppClient = Callable[..., TestClient]
UNREACHABLE = "postgresql://127.0.0.1:1/taskboard"


@pytest.fixture(autouse=True)
def _use_database(_database: str) -> None:
    """Every test of this module starts with an empty `tasks` table."""


def _assert_503(response: Any) -> None:
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert detail


def test_restart_keeps_ids_titles_due_dates_in_order(app_client: AppClient) -> None:  # AC-002.1
    first = app_client()
    created = [
        first.post("/tasks", json={"title": "A", "due_date": "2027-01-15"}).json(),
        first.post("/tasks", json={"title": "B"}).json(),
        first.post("/tasks", json={"title": "C", "due_date": "2026-02-03"}).json(),
    ]
    listed = app_client().get("/tasks").json()
    assert [(t["id"], t["title"], t["due_date"]) for t in listed] == [
        (t["id"], t["title"], t["due_date"]) for t in created
    ]
    assert [t["title"] for t in listed] == ["A", "B", "C"]


def test_second_instance_lists_task_of_first(app_client: AppClient) -> None:  # AC-002.2
    one, two = app_client(), app_client()
    response = one.post("/tasks", json={"title": "Shared"})
    assert response.status_code == 201
    listed = two.get("/tasks")
    assert listed.status_code == 200
    assert response.json() in listed.json()


def test_creation_order_holds_across_instances(app_client: AppClient) -> None:  # AC-002.2
    one, two = app_client(), app_client()
    for index, instance in enumerate((one, two, one, two)):
        assert instance.post("/tasks", json={"title": f"t{index}"}).status_code == 201
    for instance in (one, two):
        assert [t["title"] for t in instance.get("/tasks").json()] == ["t0", "t1", "t2", "t3"]


def test_unreachable_database_answers_503(app_client: AppClient) -> None:  # AC-002.3
    down = app_client(UNREACHABLE)
    _assert_503(down.get("/tasks"))
    _assert_503(down.post("/tasks", json={"title": "Lost"}))
    _assert_503(down.get("/ready"))
    assert down.get("/health").status_code == 200


def test_outage_then_recovery_without_restart(app_client: AppClient, db_proxy: Any) -> None:
    # AC-002.3
    client = app_client(db_proxy.url)
    assert client.get("/ready").status_code == 200
    assert client.get("/tasks").status_code == 200
    db_proxy.cut()
    _assert_503(client.get("/tasks"))
    _assert_503(client.post("/tasks", json={"title": "During outage"}))
    _assert_503(client.get("/ready"))
    assert client.get("/health").status_code == 200
    db_proxy.restore()
    assert client.get("/ready").status_code == 200
    assert client.get("/ready").json() == {"status": "ready"}
    assert client.get("/tasks").status_code == 200


def test_create_during_outage_is_not_stored(app_client: AppClient, db_proxy: Any) -> None:
    # AC-002.4
    client = app_client(db_proxy.url)
    assert client.post("/tasks", json={"title": "Before"}).status_code == 201
    db_proxy.cut()
    _assert_503(client.post("/tasks", json={"title": "During outage"}))
    db_proxy.restore()
    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert [t["title"] for t in listed.json()] == ["Before"]
    assert [t["title"] for t in app_client().get("/tasks").json()] == ["Before"]


def test_empty_database_lists_empty_array(app_client: AppClient) -> None:  # AC-002.5
    response = app_client().get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_create_with_due_date_is_listed(app_client: AppClient) -> None:  # AC-002.6
    client = app_client()
    response = client.post("/tasks", json={"title": "Write report", "due_date": "2027-01-15"})
    assert response.status_code == 201
    body = response.json()
    assert body["id"]
    listed = client.get("/tasks").json()
    match = [t for t in listed if t["id"] == body["id"]]
    assert len(match) == 1
    assert match[0]["title"] == "Write report"
    assert match[0]["due_date"] == "2027-01-15"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "  " + "x" * 201 + "  "},
    ],
)
def test_invalid_title_is_rejected_and_not_stored(
    app_client: AppClient, payload: dict[str, Any]
) -> None:  # AC-002.7
    client = app_client()
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert any(entry["loc"][-1] == "title" for entry in response.json()["detail"])
    assert client.get("/tasks").json() == []


def test_title_of_200_after_trim_is_stored(app_client: AppClient) -> None:  # AC-002.7
    client = app_client()
    response = client.post("/tasks", json={"title": "  " + "x" * 200 + "  "})
    assert response.status_code == 201
    assert [t["title"] for t in client.get("/tasks").json()] == ["x" * 200]
