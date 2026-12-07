"""Event storage interface and a SQLite implementation (KAN-121).

The ``EventStore`` protocol keeps the ingestion path storage-agnostic, so the
zero-setup SQLite store used for local runs can be swapped for Postgres
(KAN-122) without changing any caller.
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


_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    action TEXT,
    repo TEXT,
    sender TEXT,
    delivery_id TEXT,
    received_at TEXT NOT NULL,
    summary TEXT NOT NULL
)
"""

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


class SQLiteEventStore:
    """A small SQLite-backed store. Pass ``:memory:`` for ephemeral runs."""

    def __init__(self, path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def add(self, event: NormalizedEvent) -> None:
        data = event.to_dict()
        columns = ", ".join(_COLUMNS)
        placeholders = ", ".join("?" for _ in _COLUMNS)
        self._conn.execute(
            f"INSERT INTO events ({columns}) VALUES ({placeholders})",  # noqa: S608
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


def store_from_env() -> SQLiteEventStore:
    """Build a store from ``BEACON_DB_PATH`` (default ``:memory:``)."""
    return SQLiteEventStore(os.environ.get("BEACON_DB_PATH", ":memory:"))
