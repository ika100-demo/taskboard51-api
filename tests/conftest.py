"""Shared pytest fixtures."""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from taskboard51_api.main import app


@pytest.fixture(autouse=True)
def _empty_task_store() -> None:
    """Start every test with an empty task list (module is built by spec 001)."""
    try:
        store = importlib.import_module("taskboard51_api.tasks.store")
    except ModuleNotFoundError as exc:
        if not (exc.name or "").startswith("taskboard51_api.tasks"):
            raise
        return
    store.get_task_store().clear()


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)
