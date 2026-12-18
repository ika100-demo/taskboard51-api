---
spec_id: 001-create-and-list-in-memory-tasks
title: Create and list in-memory tasks
status: done
priority: P1
shape: service-python
---

# 001 — Create and list in-memory tasks

## Problem

The Task API has no tasks yet: it answers only health and metrics, so a client of the taskboard has nothing to record work in or show. Clients need a first, minimal way to record a task with a title and an optional due date and to read all recorded tasks back. Keeping tasks in memory gives a working API now and leaves durable storage to a later spec.

## Stories

As a taskboard client, I want to create a task with a title and, optionally, a due date, so that I can record a piece of work.

As a taskboard client, I want to list all tasks, so that I can show what has been recorded.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with the JSON body `{"title": "Write report", "due_date": "2027-01-15"}`, then the response is `201` with a JSON object holding a non-empty string `id`, `title` `"Write report"` and `due_date` `"2027-01-15"`. (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with only `{"title": "Call Anna"}`, then the response is `201` with `title` `"Call Anna"` and `due_date` `null`, and its `id` differs from the id of every task created before.
- **AC-001.3** Given tasks "A", "B" and "C" were created in that order, when a client sends `GET /tasks`, then the response is `200` with a JSON array of exactly those three objects, in creation order, each with the same `id`, `title` and `due_date` that its create response returned. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.5 on 2026-12-18: Given no task was created since the service started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given a running service, when a client sends `POST /tasks` with the `title` missing, not a string, empty, only whitespace, or longer than 200 characters after trimming, then the response is `422` naming the field `title`, and a following `GET /tasks` lists no new task.
- **AC-001.6** Given a running service, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in the form `YYYY-MM-DD` (for example `"15.01.2027"`, `"2027-02-30"` or `42`), then the response is `422` naming the field `due_date`, and a following `GET /tasks` lists no new task.

## Non-goals

- ~~Durable storage: tasks are lost when the service restarts, and each replica holds its own tasks.~~ superseded by spec 002 on 2026-12-18
- Reading a single task, changing, completing or deleting tasks.
- Filtering, sorting options and paging of the list.
- Authentication, users or per-user task lists: every caller that reaches the service may create and list all tasks, in every environment.
- Due times and time zones (a due date is a calendar date only).

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks`, exchanging JSON objects with the fields `id`, `title`, `due_date` (other option: a `/api/v1/tasks` prefix; affects AC-001.1–AC-001.6).
- **A2** `id` is a server-generated opaque string (a UUID); clients cannot choose it (other option: ascending integers starting at 1; affects AC-001.1, AC-001.2).
- **A3** `title` is trimmed of leading and trailing whitespace before it is checked and stored, and must hold 1 to 200 characters (other option: no upper limit, or 500 characters; affects AC-001.1, AC-001.5).
- **A4** `due_date` is an ISO 8601 calendar date `YYYY-MM-DD`; `null` or an absent field means no due date; dates in the past are accepted (other option: reject past dates; affects AC-001.2, AC-001.6).
- **A5** `GET /tasks` returns a bare JSON array in creation order, without paging or a count limit (other option: an object `{"items": [...]}` with paging; affects AC-001.3, AC-001.4).
- **A6** Invalid input answers the service's standard validation error (`422` with a `detail` list whose entries name the field in `loc`) (other option: `400` with a custom error body; affects AC-001.5, AC-001.6).
- **A7** Unknown fields in the create body are ignored (other option: reject them with `422`; affects AC-001.1).
- **A8** No limit on the number of tasks held in memory (other option: refuse creation above 10,000 tasks with `507`; affects AC-001.1).

## Open questions

- ~~Who may create and list tasks? The service has no authentication, so anyone who reaches it in any environment can create tasks and read all of them. (suggested: no authentication in this spec, every caller that reaches the service may create and list; alternatives: require a shared API key from an environment variable, or make writes possible only in dev; affects AC-001.1–AC-001.6 or a new criterion)~~ Answered 2026-12-18: no authentication; every caller may create and list tasks (folded into Non-goals).

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-18 created
- 2026-12-18 priority P1 proposed: P1: normal bug or feature
- 2026-12-18 amended: open question on access answered (no authentication, every caller may create and list); folded into Non-goals
- 2026-12-18 approved
- 2026-12-18 building
- 2026-12-18 done
- 2026-12-18 AC-001.4 superseded by AC-002.5
- 2026-12-18 non-goal "Durable storage" superseded by spec 002
