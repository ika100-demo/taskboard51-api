"""Smoke tests for AC-001.1 and AC-001.3 (spec 001), through the base URL only."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_ac_001_1_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(
        smoke_base_url + "/tasks",
        json={"title": title, "due_date": "2027-01-15"},
        timeout=10,
    )
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2027-01-15"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_ac_001_3_list_in_creation_order(smoke_base_url: str) -> None:  # AC-001.3
    run = uuid.uuid4()
    created = []
    for name in ("A", "B", "C"):
        response = httpx.post(
            smoke_base_url + "/tasks", json={"title": f"smoke-{run}-{name}"}, timeout=10
        )
        assert response.status_code == 201
        created.append(response.json())
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    mine = [t for t in response.json() if t["title"].startswith(f"smoke-{run}-")]
    assert mine == created


@pytest.mark.smoke
def test_smoke_ac_001_3_list_is_readable(smoke_base_url: str) -> None:  # AC-001.3
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    assert isinstance(response.json(), list)
