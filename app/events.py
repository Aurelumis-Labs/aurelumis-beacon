"""Normalized event model and GitHub webhook normalization (KAN-121).

The ingestion path maps source-specific webhook payloads onto one source-agnostic
shape so that storage, retrieval and later agent reasoning never depend on a
particular provider's JSON.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime


@dataclass
class NormalizedEvent:
    """A source-agnostic event shape stored by Beacon."""

    id: str
    source: str
    event_type: str
    action: str | None
    repo: str | None
    sender: str | None
    delivery_id: str | None
    received_at: str
    summary: str

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)


def _summary(event_type: str, action: str | None, repo: str | None, sender: str | None) -> str:
    head = f"{event_type}.{action}" if action else event_type
    where = f" on {repo}" if repo else ""
    who = f" by {sender}" if sender else ""
    return f"{head}{where}{who}"


def normalize_github(event_type: str, delivery_id: str | None, payload: dict) -> NormalizedEvent:
    """Map a raw GitHub webhook payload onto a NormalizedEvent."""
    action = payload.get("action")
    repo = (payload.get("repository") or {}).get("full_name")
    sender = (payload.get("sender") or {}).get("login")
    return NormalizedEvent(
        id=str(uuid.uuid4()),
        source="github",
        event_type=event_type,
        action=action,
        repo=repo,
        sender=sender,
        delivery_id=delivery_id,
        received_at=datetime.now(UTC).isoformat(),
        summary=_summary(event_type, action, repo, sender),
    )
