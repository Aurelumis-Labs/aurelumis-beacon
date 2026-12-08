"""Unit tests for the storage layer (KAN-122).

The SQLite store's idempotency and the backend-selection logic are unit-tested
here. ``PostgresEventStore``'s database methods need a live Postgres and are
covered by integration tests (KAN-124); constructing it is non-connecting and
is checked below.
"""

from app.events import normalize_github
from app.storage import PostgresEventStore, SQLiteEventStore, store_from_env


def _event(delivery_id):
    return normalize_github(
        "push",
        delivery_id,
        {"repository": {"full_name": "a/b"}, "sender": {"login": "x"}},
    )


def test_sqlite_dedupes_on_delivery_id():
    store = SQLiteEventStore(":memory:")
    store.add(_event("d1"))
    store.add(_event("d1"))  # replayed delivery: ignored
    assert len(store.list()) == 1


def test_sqlite_keeps_events_without_delivery_id():
    store = SQLiteEventStore(":memory:")
    store.add(_event(None))
    store.add(_event(None))  # no key to dedupe on: both kept
    assert len(store.list()) == 2


def test_sqlite_get_returns_stored_event():
    store = SQLiteEventStore(":memory:")
    event = _event("d2")
    store.add(event)
    assert store.get(event.id)["delivery_id"] == "d2"
    assert store.get("missing") is None


def test_store_from_env_defaults_to_sqlite(monkeypatch):
    monkeypatch.delenv("BEACON_STORE", raising=False)
    assert isinstance(store_from_env(), SQLiteEventStore)


def test_store_from_env_selects_postgres(monkeypatch):
    monkeypatch.setenv("BEACON_STORE", "postgres")
    monkeypatch.setenv("BEACON_DATABASE_URL", "postgresql://beacon:beacon@localhost/beacon")
    store = store_from_env()
    assert isinstance(store, PostgresEventStore)  # constructed without connecting
