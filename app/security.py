"""Webhook signature verification (KAN-121)."""

from __future__ import annotations

import hashlib
import hmac


def verify_github_signature(secret: str, body: bytes, signature_header: str | None) -> bool:
    """Verify a GitHub ``X-Hub-Signature-256`` header against the raw body.

    Fails closed: a missing secret, a missing header, or a header that is not a
    well-formed ``sha256=...`` value returns ``False``. Uses a constant-time
    comparison to avoid leaking the expected digest through timing.
    """
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    expected = f"sha256={digest}"
    return hmac.compare_digest(expected, signature_header)
