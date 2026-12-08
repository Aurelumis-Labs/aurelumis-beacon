import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_store
from app.storage import SQLiteEventStore

SECRET = "test-secret"  # noqa: S105


def _sign(body: bytes) -> str:
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", SECRET)
    store = SQLiteEventStore(":memory:")
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_valid_webhook_is_accepted_persisted_and_readable(client):
    payload = {
        "action": "opened",
        "repository": {"full_name": "Aurelumis-Labs/aurelumis-beacon"},
        "sender": {"login": "avinashpadaki1"},
    }
    body = json.dumps(payload).encode()
    headers = {
        "X-Hub-Signature-256": _sign(body),
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "abc-123",
        "Content-Type": "application/json",
    }
    resp = client.post("/webhooks/github", content=body, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "accepted"
    assert data["summary"] == (
        "pull_request.opened on Aurelumis-Labs/aurelumis-beacon by avinashpadaki1"
    )

    listed = client.get("/events").json()["events"]
    assert len(listed) == 1
    assert listed[0]["id"] == data["id"]
    assert listed[0]["event_type"] == "pull_request"
    assert listed[0]["delivery_id"] == "abc-123"

    one = client.get(f"/events/{data['id']}").json()
    assert one["summary"] == data["summary"]


def test_invalid_signature_is_rejected(client):
    body = json.dumps({"action": "x"}).encode()
    headers = {"X-Hub-Signature-256": "sha256=deadbeef", "X-GitHub-Event": "push"}
    resp = client.post("/webhooks/github", content=body, headers=headers)
    assert resp.status_code == 401
    assert client.get("/events").json()["events"] == []


def test_missing_signature_is_rejected(client):
    resp = client.post("/webhooks/github", content=b"{}", headers={"X-GitHub-Event": "push"})
    assert resp.status_code == 401


def test_invalid_json_is_rejected(client):
    body = b"not-json"
    headers = {"X-Hub-Signature-256": _sign(body), "X-GitHub-Event": "push"}
    resp = client.post("/webhooks/github", content=body, headers=headers)
    assert resp.status_code == 400


def test_non_object_payload_is_rejected(client):
    body = json.dumps([1, 2, 3]).encode()
    headers = {"X-Hub-Signature-256": _sign(body), "X-GitHub-Event": "push"}
    resp = client.post("/webhooks/github", content=body, headers=headers)
    assert resp.status_code == 400


def test_minimal_payload_summary(client):
    body = b"{}"
    headers = {"X-Hub-Signature-256": _sign(body), "X-GitHub-Event": "ping"}
    resp = client.post("/webhooks/github", content=body, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["summary"] == "ping"


def test_replayed_delivery_is_idempotent(client):
    body = json.dumps({"action": "opened", "repository": {"full_name": "a/b"}}).encode()
    headers = {
        "X-Hub-Signature-256": _sign(body),
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "dup-1",
    }
    first = client.post("/webhooks/github", content=body, headers=headers)
    second = client.post("/webhooks/github", content=body, headers=headers)
    assert first.status_code == 200
    assert second.status_code == 200
    # Same delivery id replayed: still accepted, but only one row is stored.
    assert len(client.get("/events").json()["events"]) == 1
