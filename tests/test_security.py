import hashlib
import hmac

from app.security import verify_github_signature


def test_rejects_empty_secret():
    assert verify_github_signature("", b"body", "sha256=abc") is False


def test_rejects_missing_header():
    assert verify_github_signature("s", b"body", None) is False


def test_rejects_non_sha256_header():
    assert verify_github_signature("s", b"body", "md5=abc") is False


def test_rejects_mismatched_signature():
    assert verify_github_signature("s", b"body", "sha256=deadbeef") is False


def test_accepts_matching_signature():
    secret, body = "s", b"body"
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_github_signature(secret, body, sig) is True
