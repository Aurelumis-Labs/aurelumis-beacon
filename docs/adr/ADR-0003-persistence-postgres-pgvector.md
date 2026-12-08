# ADR-0003: Persistence on Postgres + pgvector, Kafka deferred

- Status: Proposed
- Date: 2026-12-07
- Supersedes / amends: extends ADR-0002 (event ingestion and the storage interface)

## Context

ADR-0002 introduced the `EventStore` interface with a zero-setup SQLite store so
the ingestion path (KAN-121) could land without infrastructure. KAN-122
originally scoped a Docker Compose stack with Redpanda (Kafka), Postgres and
topics. We need durable, shared persistence that can also back retrieval
(semantic search over events and docs, KAN-109) without pulling a streaming
broker into the project before the value is proven.

## Decision

1. **Add a Postgres backend behind the existing `EventStore` interface.**
   `PostgresEventStore` implements the same `add` / `list` / `get` contract as
   `SQLiteEventStore`. No caller changes. The backend is chosen at runtime from
   `BEACON_STORE` (`sqlite` default, or `postgres`), with the connection string
   in `BEACON_DATABASE_URL`.

2. **SQLite stays the default** for local runs, tests and quick demos — the
   project keeps its zero-setup promise (ADR-0001). Postgres is opt-in via
   environment and Docker Compose.

3. **Provision pgvector now, use it later.** The Compose database image is
   `pgvector/pgvector:pg16` and an init script enables the `vector` extension,
   so embedding columns can be added when retrieval lands (KAN-109) without a
   migration to a different image. No vector column is added in this slice.

4. **Idempotent ingestion on the GitHub delivery id.** Both stores enforce a
   `UNIQUE(delivery_id)` constraint and insert with conflict-ignore semantics
   (`INSERT OR IGNORE` on SQLite, `ON CONFLICT (delivery_id) DO NOTHING` on
   Postgres). Replaying a webhook delivery is safe. Events without a delivery id
   (minimal or non-GitHub payloads) are always stored, since there is no key.

5. **Defer Kafka / Redpanda.** The event fan-out and a streaming broker are
   removed from this slice and reintroduced later in the roadmap, once more than
   one consumer needs the stream. Until then, ingestion writes straight to the
   store, which is sufficient for the current single-consumer path.

## Consequences

- One storage contract, two backends; swapping is an environment change, not a
  code change.
- Local development and CI need no database — SQLite in-memory keeps tests fast
  and dependency-free. `PostgresEventStore`'s database methods are verified by
  integration tests against a real Postgres (KAN-124), not unit tests.
- The system is replay-safe at the persistence layer before any broker exists,
  so adding Kafka later does not require reworking idempotency.
- pgvector being present early means retrieval (KAN-109) is an additive change.
- Trade-off: deferring Kafka means no durable event log or multi-consumer
  fan-out yet. Accepted, because the current path has a single consumer and the
  interface leaves room to add streaming without breaking callers.
