---
spec_id: 002-store-tasks-durably-in-postgresql
shape: service-python
spec_hash: e3d4c032f835
summary: Tasks stored in PostgreSQL (psycopg 3, service-owned schema), 503 on database outage, readiness checks the database
tasks:
  - id: t1
    title: Add psycopg and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t4
    title: Document the database env vars and supersede the spec 001 non-goal
    files: [docs/env-vars.md, docs/specs/001-create-and-list-in-memory-tasks/spec.md]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add the Database module and the PostgreSQL test fixture
    files: [src/taskboard51_api/db.py, tests/test_db.py, tests/conftest.py]
    covers: [AC-002.1, AC-002.3, AC-002.4]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Store tasks in PostgreSQL and answer 503 on outage
    files: [src/taskboard51_api/tasks/store.py, src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/tasks/router.py, src/taskboard51_api/main.py, tests/conftest.py, tests/test_task_store.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t2]
    done: true
---

# Plan — 002 Store tasks durably in PostgreSQL

Design: [design.md](design.md). Levels: t1, t4 → t2 → t3.

## t1 — Add psycopg and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** Make the driver and the test database available before any code imports them.

**Implementation notes:**
- `[project].dependencies`: add `psycopg[binary]>=3.2` (bundles libpq; no Dockerfile change).
- `[project.optional-dependencies].dev`: add `testcontainers[postgres]>=4.8`.
- Regenerate `uv.lock` through the devbox environment (`devbox shell` / `devbox run` runs `uv sync --all-extras`, which relocks); never `uv add` or `pip` directly.
- `devbox run audit` must stay green.

**Done when:** `uv.lock` holds both packages, `devbox run quality` and `devbox run audit` pass.

## t4 — Document the database env vars and supersede the spec 001 non-goal

**Files:** docs/env-vars.md, docs/specs/001-create-and-list-in-memory-tasks/spec.md
**Covers:** none (docs)
**Goal:** Operators find the database configuration; spec 001 no longer claims storage is in memory.

**Implementation notes:**
- `docs/env-vars.md`: new section `## Database` with `DATABASE_URL` (example `postgresql://host:5432/<db>`, no credentials in the example), the `PG*` fallback, the 3 s connect/statement timeouts, and `TEST_DATABASE_URL` (tests only), as in design.md "Configuration".
- Spec 001 `## Non-goals`: strike the bullet "Durable storage: tasks are lost when the service restarts, and each replica holds its own tasks." (`~~…~~`) and append "superseded by spec 002 on 2026-12-18"; add the changelog line `- 2026-12-18 non-goal "Durable storage" superseded by spec 002`. Change nothing else in that spec.

**Done when:** `devbox run spec-check` passes and `devbox run secrets-scan` is green.

## t2 — Add the Database module and the PostgreSQL test fixture

**Files:** src/taskboard51_api/db.py, tests/test_db.py, tests/conftest.py
**Covers:** AC-002.1, AC-002.3, AC-002.4
**Goal:** A tested `Database` that connects with the spec's timeouts, creates the schema idempotently, maps outages to `DatabaseUnavailableError`, and a session `postgres_url` fixture.

**Implementation notes:**
- `db.py` per design.md: `DatabaseUnavailableError`, `SCHEMA_SQL`, `SCHEMA_LOCK_ID`, `Database(dsn=None)` with `dsn()`, `transaction(connect_timeout=3)`, `ensure_schema()`, `ping(connect_timeout=2)`.
- `dsn()`: explicit value, else `os.environ.get("DATABASE_URL", "")`; rewrite a `postgresql+<driver>://` / `postgres+<driver>://` scheme to `postgresql://`. Resolve at each call when no explicit DSN was given.
- `transaction()`: `psycopg.connect(dsn, connect_timeout=...)`; run `ensure_schema()` once per instance (flag + `threading.Lock`; set only after success, so a failed attempt is retried); then `with conn.transaction():` `SET LOCAL statement_timeout = '3s'`, yield; always close. Catch `psycopg.OperationalError` and `psycopg.InterfaceError` and raise `DatabaseUnavailableError` from them.
- `ensure_schema()`: one transaction: `SELECT pg_advisory_xact_lock(510002)`, then `SCHEMA_SQL`.
- Log `database_unavailable` (structlog, warning) with `error=type(exc).__name__` only; never log the DSN.
- `tests/conftest.py`: add only the session fixture `postgres_url` (TEST_DATABASE_URL, else `testcontainers.postgres.PostgresContainer("postgres:16-alpine", driver=None)`); leave the existing `_empty_task_store` and `client` fixtures as they are (t3 replaces them).
- `tests/test_db.py`: schema created twice without error; `ping()` true on `postgres_url`, false on `postgresql://127.0.0.1:1/taskboard` within ~3 s; `transaction()` raises `DatabaseUnavailableError` on the unreachable DSN and through a cut `OutageProxy`, and works again after `restore()`; a statement past the timeout (`SELECT pg_sleep(4)`) raises `DatabaseUnavailableError`; an exception inside `transaction()` rolls back an insert; DSN normalisation.
- mypy strict must pass.

**Done when:** `tests/test_db.py` passes, all spec 001 tests still pass, `devbox run quality` is green.

## t3 — Store tasks in PostgreSQL and answer 503 on outage

**Files:** src/taskboard51_api/tasks/store.py, src/taskboard51_api/tasks/__init__.py, src/taskboard51_api/tasks/router.py, src/taskboard51_api/main.py, tests/conftest.py, tests/test_task_store.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** Replace the in-memory store with the PostgreSQL one behind the same HTTP contract, add the outage answers and the database readiness check.

**Implementation notes:**
- `store.py`: `TaskStore(database)` with `add` (`INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s) RETURNING id, title, due_date`, uuid4 id), `list` (`ORDER BY seq`), `clear` (`TRUNCATE tasks RESTART IDENTITY`); map rows to `Task` with `id` as `str(uuid)`. Remove the in-memory store and module singleton. `get_task_store(request: Request) -> TaskStore` returns `request.app.state.task_store`.
- `router.py`: keep routes, status codes and `task_created` log; touch only if the dependency signature requires it.
- `__init__.py`: re-export `router`, `get_task_store`, `TaskStore`; docstring names spec 002.
- `main.py`: `create_app(database_url: str | None = None) -> FastAPI` building `Database` and `TaskStore` into `app.state`, `MetricsMiddleware`, routers, `/health`, `/ready`, `/ping`, `/metrics`; exception handler `DatabaseUnavailableError` → `503 {"detail": "The task store is unavailable. Try again later."}`; `/ready` → `200 {"status": "ready"}` when `ping()` else `503 {"detail": "The database cannot be reached."}`; `app = create_app()`. Logging/tracing configuration stays module-level, instrumentation per app.
- Nothing connects at import or startup (no lifespan work): the service starts with the database down.
- `tests/conftest.py`: replace `_empty_task_store` with the autouse `_database` fixture (monkeypatch `DATABASE_URL` to `postgres_url`, ensure schema, truncate); keep `client` (`TestClient(app)`); add `app_client` factory and `db_proxy` (`OutageProxy.for_url(postgres_url)`, closed after the test) exactly as named in design.md "Testing seam".
- `tests/test_task_store.py`: rewrite for the PostgreSQL store against `postgres_url`: creation order, due date round-trip, unique ids, `clear`, two `TaskStore`s on one database see each other's tasks, `DatabaseUnavailableError` on an unreachable DSN.
- The contract check (`tests/test_contract.py`) needs no override: the module-level `app` reaches the test database through `DATABASE_URL`.

**Done when:** all acceptance tests for AC-002.1 to AC-002.7 pass, the spec 001 acceptance tests and the contract check still pass, and `devbox run ci` is green.
