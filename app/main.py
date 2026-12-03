"""Aurelumis Beacon: hello service (KAN-106).

Exposes a health endpoint that reports the active run mode so CI, probes and
the demo console can tell which environment they are talking to.
"""

import os

from fastapi import FastAPI

ALLOWED_MODES = ("local", "azure", "demo")

app = FastAPI(title="Aurelumis Beacon", version="0.1.0")


def get_mode() -> str:
    """Return the run mode from BEACON_MODE (default: local)."""
    mode = os.environ.get("BEACON_MODE", "local")
    if mode not in ALLOWED_MODES:
        msg = f"BEACON_MODE must be one of {ALLOWED_MODES}, got {mode!r}"
        raise ValueError(msg)
    return mode


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": get_mode()}
