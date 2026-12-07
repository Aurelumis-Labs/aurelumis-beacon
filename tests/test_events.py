import pytest
from fastapi.testclient import TestClient

from app.main import app, get_store
from app.storage import SQLiteEventStore


@pytest.fixture
def client():
    store = SQLiteEventStore(":memory:")
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_events_empty_by_default(client):
    assert client.get("/events").json() == {"events": []}


def test_get_missing_event_returns_404(client):
    resp = client.get("/events/does-not-exist")
    assert resp.status_code == 404
