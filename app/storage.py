"""Event storage interface with SQLite and Postgres implementations.

The ``EventStore`` protocol keeps the ingestion path storage-agnostic. The
zero-setup SQLite store (KAN-121) remains the default for local runs and tests;
``PostgresEventStore`` (KAN-122) adds a Postgres + pgvector backend for shared
and deployed environments. Callers select a backend through ``store_from_env``
and never depend on the concrete class.

Both stores are idempotent on the GitHub delivery id: replaying the same
delivery never creates a duplicate row. Events without a delivery id (minimal
or non-GitHub payloads) are always inserted, since there is no key to dedupe on.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Protocol

from app.events import NormalizedEvent


class EventStore(Protocol):
    """Minimal persistence contract for normalized events."""

    def add(self, event: NormalizedEvent) -> None: ...
    def list(self, limit: int = 50) -> list[dict]: ...
    def get(self, event_id: str) -> dict | None: ...


_COLUMNS = (
    "id",
    "source",
    "event_type",
    "action",
    "repo",
    "sender",
    "delivery_id",
    "received_at",
    "summary",
)

# A UNIQUE constraint on delivery_id gives replay-safe ingestion. SQLite and
# Postgres both treat NULLs as distinct under UNIQUE, so events without a
# delivery id are never deduped away.
_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    action TEXT,
    repo TEXT,
    sender TEXT,
    delivery_id TEXT UNIQUE,
    received_at TEXT NOT NULL,
    summary TEXT NOT NULL
)
"""

_PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    action TEXT,
    repo TEXT,
    sender TEXT,
    delivery_id TEXT UNIQUE,
    received_at TEXT NOT NULL,
    summary TEXT NOT NULL
)
"""


class SQLiteEventStore:
    """A small SQLite-backed store. Pass ``:memory:`` for ephemeral runs."""

    def __init__(self, path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(_SQLITE_SCHEMA)
        self._conn.commit()

    def add(self, event: NormalizedEvent) -> None:
        data = event.to_dict()
        columns = ", ".join(_COLUMNS)
        placeholders = ", ".join("?" for _ in _COLUMNS)
        # OR IGNORE makes a replayed delivery id a no-op instead of an error.
        self._conn.execute(
            f"INSERT OR IGNORE INTO events ({columns}) VALUES ({placeholders})",  # noqa: S608
            [data[column] for column in _COLUMNS],
        )
        self._conn.commit()

    def list(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM events ORDER BY received_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]

    def get(self, event_id: str) -> dict | None:
        row = self._conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return dict(row) if row else None


class PostgresEventStore:
    """A Postgres-backed store (KAN-122).

    The connection is opened lazily on first use, so constructing the store
    never requires a live database — ``store_from_env`` can select it without
    connecting. The database methods are exercised by integration tests against
    a real Postgres (KAN-124) rather than unit tests, hence the coverage pragmas.
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._conn = None  # type: ignore[var-annotated]

    def _connect(self):  # pragma: no cover - needs a live database
        if self._conn is None:
            import psycopg

            self._conn = psycopg.connect(self._dsn, autocommit=True)
            self._conn.execute(_PG_SCHEMA)
        return self._conn

    def add(self, event: NormalizedEvent) -> None:  # pragma: no cover - needs a live database
        data = event.to_dict()
        columns = ", ".join(_COLUMNS)
        placeholders = ", ".join(["%s"] * len(_COLUMNS))
        self._connect().execute(
            f"INSERT INTO events ({columns}) VALUES ({placeholders}) "  # noqa: S608
            "ON CONFLICT (delivery_id) DO NOTHING",
            [data[column] for column in _COLUMNS],
        )

    def list(self, limit: int = 50) -> list[dict]:  # pragma: no cover - needs a live database
        cur = self._connect().execute(
            "SELECT * FROM events ORDER BY received_at DESC LIMIT %s", (limit,)
        )
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]

    def get(self, event_id: str) -> dict | None:  # pragma: no cover - needs a live database
        cur = self._connect().execute("SELECT * FROM events WHERE id = %s", (event_id,))
        row = cur.fetchone()
        if row is None:
            return None
        cols = [c.name for c in cur.description]
        return dict(zip(cols, row, strict=True))


def store_from_env() -> EventStore:
    """Build a store from the environment.

    ``BEACON_STORE`` selects the backend (``sqlite`` default, or ``postgres``).
    SQLite reads ``BEACON_DB_PATH`` (default ``:memory:``). Postgres reads the
    connection string from ``BEACON_DATABASE_URL`` (or ``DATABASE_URL``).
    """
    backend = os.environ.get("BEACON_STORE", "sqlite").lower()
    if backend == "postgres":
        dsn = os.environ.get("BEACON_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
        return PostgresEventStore(dsn)
    return SQLiteEventStore(os.environ.get("BEACON_DB_PATH", ":memory:"))
