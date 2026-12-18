# Design — 002 Store tasks durably in PostgreSQL

## Decisions

- Tasks live in one PostgreSQL table, reached through **psycopg 3** (`psycopg[binary]`, sync API, no ORM): two statements do not need an ORM, and the existing handlers are sync. Feature-outliving choice (new technology, service-owned schema): ADR to be created with `cplat adr add postgresql-task-storage --decision "Tasks are stored in PostgreSQL through psycopg 3; the service creates its schema idempotently at first connection"`.
- **One connection per request, no pool.** `psycopg.connect(dsn, connect_timeout=3)` per request, closed after it. A pool's background reconnect backs off exponentially after an outage, so recovery time would be unbounded and the outage tests flaky; a fresh connection fails fast while the database is down (`503`) and works on the first request after it is back (AC-002.3, AC-002.4). Two replicas at task-board load make the connect cost negligible; a pool is a later optimisation behind the same `Database` interface.
- **Creation order comes from the database:** column `seq BIGINT GENERATED ALWAYS AS IDENTITY`, `GET /tasks` orders by `seq` (AC-002.1, AC-002.2; note "order by a database-assigned sequence").
- **Schema is created by the service itself**, idempotently and lazily: the first successful connection of each `Database` runs `CREATE TABLE IF NOT EXISTS` inside a transaction holding `pg_advisory_xact_lock(510002)`, so two replicas starting at once do not race on the catalog. No migration tool for one table; a later schema change brings one (ADR).
- **The service starts with the database down.** Nothing connects at import or startup; `/ready` answers `503` until a connection succeeds, `/health` stays `200`. Lazy connection also keeps the module-level `app` usable by `TestClient(app)` without a lifespan (the contract check and `tests/test_metrics.py` do exactly that).
- **Timeouts:** `connect_timeout=3` (libpq, whole connection setup) for `/tasks`, `connect_timeout=2` for `/ready`; every transaction starts with `SET LOCAL statement_timeout = '3s'` (works behind a transaction-mode pooler, unlike a startup `options` parameter).
- **Failure mapping:** `psycopg.OperationalError` (connection refused or reset, connect timeout, `QueryCanceled` from the statement timeout) and `psycopg.InterfaceError` become `DatabaseUnavailableError`; one exception handler answers `503 {"detail": "The task store is unavailable. Try again later."}` and logs `database_unavailable` with the exception class only (never the DSN, it carries the password). A create runs in one transaction that commits only after the `INSERT ... RETURNING` succeeded; any failure rolls it back (AC-002.4).
- **Configuration:** `DATABASE_URL` when set; otherwise an empty DSN, so libpq reads `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` (both provided by the system). A SQLAlchemy-style scheme `postgresql+<driver>://` is normalised to `postgresql://`. The DSN is resolved at each connect when no explicit URL was given, so tests can set the env var after import.
- **App factory:** `create_app(database_url: str | None = None) -> FastAPI`; `main.app = create_app()`. Tests build a second instance or a "restarted" one with `create_app(url)` against the same database (AC-002.1, AC-002.2), and an unreachable one with an `OutageProxy` or an unreachable DSN (AC-002.3, AC-002.4).
- **Ids** stay `str(uuid.uuid4())` generated in Python (spec 001 A2), stored as `UUID`, returned as its canonical string.
- **Tests use a real PostgreSQL via testcontainers** (`postgres:16-alpine`, session-scoped); `TEST_DATABASE_URL`, when set, is used instead and no container starts (self-hosted runners without Docker, a local server). No credential literal appears in code: the container generates its URL.
- The HTTP contract of spec 001 is unchanged: models, validation and the native `422` stay as they are.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard51_api/db.py` | `Database` (DSN resolution, connect with timeouts, lazy idempotent schema, `ping`), `DatabaseUnavailableError` | new |
| `src/taskboard51_api/tasks/store.py` | `TaskStore` over `Database` (`add`, `list`, `clear`); `get_task_store(request)` dependency | changed (in-memory store removed) |
| `src/taskboard51_api/tasks/router.py` | same routes; dependency type unchanged in name | changed (only if the dependency signature needs it) |
| `src/taskboard51_api/tasks/__init__.py` | re-exports `router`, `get_task_store`, `TaskStore` | changed |
| `src/taskboard51_api/main.py` | `create_app()`, `503` handler, `/ready` checks the database | changed |

Interfaces (signatures, not code):

```python
# db.py
class DatabaseUnavailableError(Exception): ...

SCHEMA_LOCK_ID = 510002
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         UUID        NOT NULL UNIQUE,
    title      TEXT        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   DATE        NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)"""

class Database:
    def __init__(self, dsn: str | None = None) -> None: ...   # None: resolve from env at each connect
    def dsn(self) -> str: ...                                  # explicit, else DATABASE_URL, else "" (PG* vars); normalises "+driver"
    @contextmanager
    def transaction(self, connect_timeout: int = 3) -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
        # connect; ensure_schema once per instance; BEGIN; SET LOCAL statement_timeout = '3s';
        # yield; COMMIT on success, ROLLBACK on error; always close.
        # OperationalError / InterfaceError -> DatabaseUnavailableError (chained)
    def ensure_schema(self) -> None: ...                       # advisory xact lock + SCHEMA_SQL; sets the once-flag (thread-safe)
    def ping(self, connect_timeout: int = 2) -> bool: ...      # SELECT 1 via transaction(); False on DatabaseUnavailableError

# tasks/store.py
class TaskStore:
    def __init__(self, database: Database) -> None: ...
    def add(self, title: str, due_date: date | None) -> Task: ...  # INSERT (id, title, due_date) RETURNING id, title, due_date
    def list(self) -> list[Task]: ...                                # SELECT id, title, due_date FROM tasks ORDER BY seq
    def clear(self) -> None: ...                                     # TRUNCATE tasks RESTART IDENTITY (test seam)
def get_task_store(request: Request) -> TaskStore: ...               # request.app.state.task_store

# main.py
def create_app(database_url: str | None = None) -> FastAPI: ...
    # app.state.database = Database(database_url); app.state.task_store = TaskStore(app.state.database)
    # middleware, routers, exception handler DatabaseUnavailableError -> 503, /health /ready /ping /metrics
app = create_app()
```

Logging and tracing setup (`configure_logging`, `configure_tracing`) stay module-level in `main.py`, run once; `FastAPIInstrumentor.instrument_app` runs per created app when tracing is enabled.

## Contract

Unchanged from spec 001 (A2), plus the outage answers. `application/json`, no authentication.

`POST /tasks`

- Request `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` optional; unknown fields ignored.
- `201` → `{"id": string (UUID), "title": string (trimmed), "due_date": "YYYY-MM-DD" | null}`; stored, listed by every following `GET /tasks` on any instance (AC-002.2, AC-002.6).
- `422` → FastAPI native `{"detail": [{"loc": ["body", "<field>"], "msg": string, "type": string, ...}]}`, nothing stored; `title` missing gives `type: "missing"`, empty, whitespace-only or over 200 characters after trimming gives `type: "value_error"` (contract rules `title-required`, `title-min`, `title-max`; AC-002.7). Validation runs before any database access, so a `422` is returned even while the database is down.
- `503` → `{"detail": "The task store is unavailable. Try again later."}` when the database cannot be reached or a statement exceeds 3 s; nothing stored (AC-002.3, AC-002.4).

`GET /tasks`

- `200` → JSON array of task objects, ordered by creation (`seq`), unpaged; `[]` when none is stored (AC-002.1, AC-002.5).
- `503` → `{"detail": "The task store is unavailable. Try again later."}` (AC-002.3).

`GET /ready` → `200 {"status": "ready"}` when `SELECT 1` succeeds within a 2 s connect timeout; otherwise `503 {"detail": "The database cannot be reached."}`. Recovers on the first probe after the database is back, no restart (AC-002.3).

`GET /health` → `200 {"status": "ok"}` regardless of the database.

Tests assert status codes, that `detail` is a non-empty string, and `loc[-1]` of `422` entries; not the exact `detail` texts.

## Testing seam

`tests/conftest.py` provides (t2 adds `postgres_url`, t3 the rest):

| Fixture | Scope | What |
|---|---|---|
| `postgres_url` | session | `TEST_DATABASE_URL` if set, else a `testcontainers` `PostgresContainer("postgres:16-alpine", driver=None)` URL |
| `_database` | autouse, function | sets env `DATABASE_URL` to `postgres_url` (monkeypatch), ensures the schema and truncates `tasks`, so every test starts with an empty table; the module-level `app` uses it |
| `client` | function | `TestClient(app)` (module-level app, test database) |
| `app_client` | function | factory `(database_url: str \| None = None) -> TestClient` over a fresh `create_app(database_url or postgres_url)`: a second instance or a restarted one (AC-002.1, AC-002.2) |
| `db_proxy` | function | `scripts.outage_proxy.OutageProxy.for_url(postgres_url)`; `app_client(db_proxy.url)` reaches the database through it; `cut()` / `restore()` simulate the outage (AC-002.3, AC-002.4) |

An unreachable DSN for a never-reachable instance: `postgresql://127.0.0.1:1/taskboard` (no credentials, refused at once).

Smoke tests (deployed instance) keep asserting only on their own `smoke-<uuid>` tasks; `/ready` returning `200` is a read-only check that the deployed instance reaches its database.

## Data

Table `tasks` as in `SCHEMA_SQL` above, created by `Database.ensure_schema()`. `seq` gives the order; `id` is the public identifier; `created_at` is for operators only and is not exposed. The check constraint mirrors the API validation. The database role must be allowed to create the table in its default schema (the system's `postgres` resource owns the database).

## Configuration

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | unset | libpq URL, e.g. `postgresql://host:5432/<db>`; when unset, libpq reads `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`. Provided by the system's `postgres` resource. |
| `TEST_DATABASE_URL` | unset | tests only: use this PostgreSQL instead of starting a container. |

No gitops change: the system plan's gitops part already wires the `postgres` resource env and 2 replicas in dev; the probes stay `/health` (liveness) and `/ready` (readiness).
