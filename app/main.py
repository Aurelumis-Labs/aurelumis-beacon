"""Aurelumis Beacon service.

Endpoints:
- ``GET  /health``            run-mode probe (KAN-106)
- ``POST /webhooks/github``   ingest a signed GitHub webhook (KAN-121)
- ``GET  /events``            list normalized, persisted events (KAN-121)
- ``GET  /events/{id}``       fetch one persisted event (KAN-121)
"""

from __future__ import annotations

import json
import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request

from app.events import normalize_github
from app.security import verify_github_signature
from app.storage import EventStore, store_from_env

ALLOWED_MODES = ("local", "azure", "demo")

app = FastAPI(title="Aurelumis Beacon", version="0.1.0")
app.state.store = store_from_env()


def get_mode() -> str:
    """Return the run mode from BEACON_MODE (default: local)."""
    mode = os.environ.get("BEACON_MODE", "local")
    if mode not in ALLOWED_MODES:
        msg = f"BEACON_MODE must be one of {ALLOWED_MODES}, got {mode!r}"
        raise ValueError(msg)
    return mode


def get_store() -> EventStore:
    """Return the application's event store (overridable in tests)."""
    return app.state.store


StoreDep = Annotated[EventStore, Depends(get_store)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": get_mode()}


@app.post("/webhooks/github")
async def github_webhook(request: Request, store: StoreDep) -> dict[str, str]:
    """Verify a GitHub webhook's signature, normalize it and persist it."""
    body = await request.body()
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_github_signature(secret, body, signature):
        raise HTTPException(status_code=401, detail="invalid or missing signature")
    try:
        payload = json.loads(body) if body else {}
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="invalid JSON body") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="payload must be a JSON object")
    event_type = request.headers.get("X-GitHub-Event", "unknown")
    delivery_id = request.headers.get("X-GitHub-Delivery")
    event = normalize_github(event_type, delivery_id, payload)
    store.add(event)
    return {"status": "accepted", "id": event.id, "summary": event.summary}


@app.get("/events")
def list_events(store: StoreDep, limit: int = 50) -> dict[str, list[dict]]:
    return {"events": store.list(limit)}


@app.get("/events/{event_id}")
def get_event(event_id: str, store: StoreDep) -> dict:
    event = store.get(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="event not found")
    return event
