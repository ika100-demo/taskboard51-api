# Design — 001 Create and list in-memory tasks

## Decisions

- Tasks live in a process-local `TaskStore` (a list guarded by a `threading.Lock`), reached through the FastAPI dependency `get_task_store()`. Sync endpoints run in FastAPI's thread pool, so the lock keeps create and list consistent; a dependency gives tests one seam to reset or replace the store. Durable storage is a non-goal; a later spec swaps the store behind the same interface. Feature-local, no ADR.
- Validation uses FastAPI's native `422` (spec A6), no custom error handler: the platform's contract check and clients already understand that format.
- `title` is a strict string (`StrictStr`): pydantic's lax mode would not coerce numbers, but strict makes "not a string" explicit (AC-001.5). It is trimmed before the length check (A3).
- `due_date` is validated by a `mode="before"` validator that accepts only `None` or a `str` matching `^\d{4}-\d{2}-\d{2}$` and then parses it with `date.fromisoformat`. Plain `datetime.date` is not used: in lax mode pydantic accepts integers as Unix timestamps (`0` would become `1970-01-01`), and `fromisoformat` alone also accepts `20270115` (AC-001.6).
- Ids are `str(uuid.uuid4())` (A2).
- Unknown body fields are ignored (pydantic default `extra="ignore"`, A7). No count limit (A8).

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard51_api/tasks/__init__.py` | package; re-exports `router`, `get_task_store` | new |
| `src/taskboard51_api/tasks/models.py` | `TaskCreate` (input + validation), `Task` (output) | new |
| `src/taskboard51_api/tasks/store.py` | `TaskStore` (thread-safe, in-memory), `get_task_store()` singleton | new |
| `src/taskboard51_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard51_api/main.py` | `app.include_router(tasks.router)` | changed |

Interfaces (signatures, not code):

```python
# models.py
class TaskCreate(BaseModel):          # extra ignored
    title: StrictStr                  # field_validator: strip, then 1..200 chars else ValueError
    due_date: date | None = None      # field_validator(mode="before"): None | "YYYY-MM-DD" str only

class Task(BaseModel):
    id: str
    title: str
    due_date: date | None             # serialised as "YYYY-MM-DD" or null

# store.py
class TaskStore:
    def add(self, title: str, due_date: date | None) -> Task: ...   # generates uuid4 id, appends
    def list(self) -> list[Task]: ...                                # copy, creation order
    def clear(self) -> None: ...                                     # test seam
def get_task_store() -> TaskStore: ...                               # module-level singleton
```

## Contract

Both endpoints exchange `application/json`. No authentication.

`POST /tasks`

- Request body: `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` optional (absent = `null`); other fields are ignored.
- `title`: required, JSON string; leading/trailing whitespace is trimmed; after trimming 1 to 200 characters. The stored and returned title is the trimmed one.
- `due_date`: `null`, absent, or a JSON string of form `YYYY-MM-DD` that is a real calendar date; past dates are accepted.
- `201` → `{"id": string (UUID, non-empty, unique), "title": string, "due_date": "YYYY-MM-DD" | null}` (AC-001.1, AC-001.2).
- `422` → FastAPI's native body, nothing stored (AC-001.5, AC-001.6):
  `{"detail": [{"loc": ["body", "<field>"], "msg": string, "type": string, ...}, ...]}`.
  `<field>` is `title` or `due_date`; `loc[-1]` is the field name. Tests assert the status, and that some entry's `loc` ends in the field; they do not assert `msg` or `type` texts. A missing title gives `type: "missing"`; the other title and due_date failures may give `string_type` or `value_error`.
- A body that is not a JSON object also gives native `422`.

`GET /tasks`

- `200` → JSON array of task objects (same shape as the `201` body), in creation order, unpaged; `[]` when none was created since start (AC-001.3, AC-001.4).

Each replica holds its own tasks; a restart empties the list.

## Testing seam

`taskboard51_api.tasks.store.get_task_store().clear()` empties the store. `tests/conftest.py` gets an autouse fixture that clears it before each test, so in-process tests start from an empty list (AC-001.4). Smoke tests run against a shared instance: they assert on the tasks they created (`smoke-<uuid>` titles) appearing in order in the list, never on the list's total length; they create data, so they carry `@pytest.mark.writes`.

## Data

In memory only: `list[Task]` in `TaskStore`. No schema, migration, env var or gitops change.
