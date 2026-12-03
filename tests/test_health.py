import pytest
from fastapi.testclient import TestClient

from app.main import app, get_mode

client = TestClient(app)


def test_health_defaults_to_local(monkeypatch):
    monkeypatch.delenv("BEACON_MODE", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "local"}


def test_health_reports_demo_mode(monkeypatch):
    monkeypatch.setenv("BEACON_MODE", "demo")
    assert client.get("/health").json()["mode"] == "demo"


def test_invalid_mode_is_rejected(monkeypatch):
    monkeypatch.setenv("BEACON_MODE", "prod")
    with pytest.raises(ValueError, match="BEACON_MODE"):
        get_mode()
