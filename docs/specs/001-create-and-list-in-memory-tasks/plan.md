---
spec_id: 001-create-and-list-in-memory-tasks
shape: service-python
spec_hash: 073120084854
summary: In-memory POST /tasks and GET /tasks with title and optional due date
tasks:
  - id: t1
    title: Add task models and in-memory TaskStore
    files: [src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/tasks/models.py, src/taskboard51_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks
    files: [src/taskboard51_api/tasks/router.py, src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/main.py, tests/conftest.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list in-memory tasks

Design: [design.md](design.md).

## t1 — Add task models and in-memory TaskStore

**Files:** src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/tasks/models.py, src/taskboard51_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6
**Goal:** The validation rules and the storage behind the endpoints, unit-tested without HTTP.

**Implementation notes:**
- `models.py`: `TaskCreate` with `title: StrictStr` and a `field_validator` that strips and enforces 1..200 characters (raise `ValueError`); `due_date: date | None = None` with a `mode="before"` validator accepting only `None` or a `str` matching `^\d{4}-\d{2}-\d{2}$`, parsed with `date.fromisoformat` (invalid dates such as `2027-02-30` raise `ValueError`; ints like `42` and `0` are rejected).
- `Task` output model: `id: str`, `title: str`, `due_date: date | None` (JSON `"YYYY-MM-DD"` or `null`).
- `store.py`: `TaskStore` with `add`, `list` (returns a copy, creation order), `clear`; one `threading.Lock` around the list; ids `str(uuid.uuid4())`. `get_task_store()` returns a module-level singleton.
- `__init__.py`: package docstring only in this task (t2 adds the re-exports).
- Unit tests: title trim, 200 vs 201 chars after trim, whitespace-only, non-string; due_date valid, null/absent, `15.01.2027`, `2027-02-30`, `20270115`, `42`, `0`; store order, unique ids, `clear`.
- mypy strict must pass.

**Done when:** the unit tests pass and `devbox run quality` is green; acceptance tests still fail (no routes yet).

## t2 — Expose POST /tasks and GET /tasks

**Files:** src/taskboard51_api/tasks/router.py, src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/main.py, tests/conftest.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6
**Goal:** Wire the store to HTTP per the contract in design.md.

**Implementation notes:**
- `router.py`: `APIRouter(tags=["tasks"])`; `POST /tasks` (`status_code=201`, `response_model=Task`) takes `TaskCreate` and `store: TaskStore = Depends(get_task_store)`; `GET /tasks` (`response_model=list[Task]`). Sync handlers.
- Log one structlog event `task_created` with the id (not the title) on create.
- `__init__.py`: re-export `router` and `get_task_store`.
- `main.py`: `app.include_router(tasks.router)`; no other change to health/ready/metrics.
- `tests/conftest.py`: add an autouse fixture that calls `get_task_store().clear()` before each test; keep the `client` fixture.
- Native FastAPI 422 only, no custom exception handler.

**Done when:** all acceptance tests for AC-001.1 to AC-001.6 pass, plus `devbox run ci`.
