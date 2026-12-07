# ADR-0002: Event ingestion — signed webhooks and a storage interface

- Status: Proposed
- Date: 2026-12-06
- Deciders: Avinash Padaki
- Related: KAN-107 (epic story), KAN-121 (this slice)

## Context

Beacon needs its first real capability beyond `/health`: ingesting events. The full
target (KAN-107) is webhooks → Kafka / Redpanda → Postgres + pgvector, with idempotent
consumers and a dead-letter topic. Building all of that before anything runs end to end
would leave the repository with a large design and no working slice to show or test.

## Decision

Ship a thin but complete vertical slice first:

1. A FastAPI receiver at `POST /webhooks/github` that verifies the
   `X-Hub-Signature-256` HMAC-SHA256 signature against the **raw** request body and
   **fails closed** on a missing secret, a missing or malformed header, or a mismatch.
2. A source-agnostic `NormalizedEvent` shape and a `normalize_github` mapper, so storage
   and later reasoning never depend on a provider's JSON.
3. An `EventStore` protocol with a `SQLiteEventStore` implementation selected by
   `BEACON_DB_PATH`, giving a zero-infrastructure local run.
4. Read endpoints `GET /events` and `GET /events/{id}`.

Kafka / Redpanda transport, Postgres + pgvector, idempotency and the dead-letter topic
(KAN-122, KAN-123) are deferred. The `EventStore` protocol is the seam that lets the
SQLite store be replaced by Postgres without touching callers.

## Consequences

- A newcomer can clone the repo, run it with no infrastructure, send a signed webhook,
  and read the stored event back — the "clone and run" bar for the project.
- Signature verification is present from the first ingestion commit (security-first).
- SQLite is single-node and not the production target; durability, concurrency and
  vector search arrive with the Postgres store.
- Raw-payload retention and event-schema versioning are not included here; they come
  with KAN-123.
