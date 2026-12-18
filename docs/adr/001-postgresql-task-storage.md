# ADR-001: Postgresql task storage

**Status:** Proposed (2026-12-18)

## Context

Spec 002 requires tasks to survive restarts and be shared by several replicas, which the in-memory store of spec 001 cannot do. The system plan provides PostgreSQL and its environment variables.

## Decision

Tasks are stored in PostgreSQL through psycopg 3; the service creates its schema idempotently at first connection

## Consequences

Tasks are durable and shared across replicas. Each request opens its own connection (no pool) with short timeouts, so recovery after an outage is immediate. Creation order comes from a `seq` identity column; the schema is created under an advisory lock so replicas starting together do not collide. Tests need Docker (testcontainers) or `TEST_DATABASE_URL`. See design.md for details.
