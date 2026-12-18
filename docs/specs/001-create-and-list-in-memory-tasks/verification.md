# Verification — 001 Create and list in-memory tasks

**Commit:** fe46aca · **Base:** 7868364 · **Trace:** 6/6 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, smoke `tests/test_smoke_ac_001_1.py::test_smoke_ac_001_1_create_task` | `src/taskboard51_api/tasks/router.py:19`, `src/taskboard51_api/tasks/store.py:19`, `src/taskboard51_api/main.py:25` | asserts 201, non-empty string `id`, exact `title` and `due_date` `"2027-01-15"` |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date_has_unique_id` | `src/taskboard51_api/tasks/store.py:21` (`uuid4`), `src/taskboard51_api/tasks/models.py:19` | creates 3 earlier tasks, then asserts 201, `title` "Call Anna", `due_date` null, 4 distinct ids incl. the new one |
| AC-001.3 | met | `tests/test_tasks.py::test_list_returns_tasks_in_creation_order`, smoke `tests/test_smoke_ac_001_1.py::test_smoke_ac_001_3_list_in_creation_order` | `src/taskboard51_api/tasks/router.py:27`, `src/taskboard51_api/tasks/store.py:26` | exactly 3 entries, each `id`/`title`/`due_date` equal to the create response, order C, A, B (non-alphabetical, so order is creation order); smoke filters on its own `smoke-<uuid>` prefix |
| AC-001.4 | met | `tests/test_tasks.py::test_list_is_empty_initially` | `src/taskboard51_api/tasks/store.py:17`, autouse reset `tests/conftest.py:13` | asserts 200 and `== []` |
| AC-001.5 | met | `tests/test_tasks.py::test_invalid_title_is_rejected` (missing, null, 42, list, "", "   ", 201 chars, 201 chars padded), `tests/test_tasks.py::test_title_is_trimmed_and_limit_is_200_after_trim` | `src/taskboard51_api/tasks/models.py:18` (`StrictStr`), `src/taskboard51_api/tasks/models.py:23` (trim, 1..200) | each asserts 422, a `detail` entry whose `loc` ends in `title`, and a following `GET /tasks` equal to `[]`; boundary 200-after-trim accepted |
| AC-001.6 | met | `tests/test_tasks.py::test_invalid_due_date_is_rejected` ("15.01.2027", "2027-02-30", 42, "", "2027-1-5") | `src/taskboard51_api/tasks/models.py:32` (regex `^\d{4}-\d{2}-\d{2}$` then `date.fromisoformat`) | each asserts 422, `loc` ending in `due_date`, and `GET /tasks` equal to `[]`; all three spec examples covered |

## Non-goals

No durable storage, no single-task read, update, complete or delete routes, no filtering/sorting/paging, no authentication, no time or time-zone handling. Header, health, ready and metrics endpoints unchanged (`main.py` gains only the router import and `include_router`). ✔

## Deviations from the plan

- `tests/test_tasks.py` and `tests/test_smoke_ac_001_1.py` are in no task's `files`: acceptance tests written in the red-test commits (f90ca18, 7462ce2, 12def27) before the tasks; acceptable.
- `tests/conftest.py` (t2) was changed in the red-test commits, not in t2 (t2 commit notes "conftest.py unchanged"); the autouse store reset tolerates the then-missing `tasks` module. Acceptable: it implements the design's testing seam.
- The AC-001.3 smoke test lives in `tests/test_smoke_ac_001_1.py` (file named after AC-001.1); `cplat spec trace` counts it. Acceptable.
- All tasks `done: true`. No `ux.md` (API only).

## Contract

Matches `design.md`: `POST /tasks` 201 with `{id, title, due_date}`, trimmed title, `due_date` "YYYY-MM-DD" or null, native FastAPI 422 without a custom handler, unknown fields ignored (pydantic default; unit test `tests/test_task_models.py::test_unknown_fields_are_ignored`); `GET /tasks` bare array in creation order. Store is lock-guarded and reached via `get_task_store()` dependency as decided. `task_created` log carries the id only. ✔

**Result:** pass

## Mutation check (report only)

15 of 15 mutants of the changed code were caught by the acceptance tests (100 %; spec 152, report only).
