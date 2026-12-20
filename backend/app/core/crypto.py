"""Helpers for keyed OTP hashing and constant-time comparisons."""

import hashlib
import hmac

from app.core.config import get_settings


def _derive(label: str) -> bytes:
    return hashlib.sha256(f"{label}:{get_settings().app_secret_key}".encode()).digest()


def code_digest(scope: str, value: str) -> str:
    """Keyed hash for one-time codes. Never store the codes themselves."""
    return hmac.new(_derive("codes"), f"{scope}:{value}".encode(), hashlib.sha256).hexdigest()


def digests_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)
