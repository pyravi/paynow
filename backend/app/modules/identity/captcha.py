"""Captcha verification. Fails closed: if the provider cannot be reached, the request is rejected."""

import httpx

from app.core.config import get_settings
from app.core.errors import CaptchaFailed

VERIFY_URLS = {
    "turnstile": "https://challenges.cloudflare.com/turnstile/v0/siteverify",
    "hcaptcha": "https://api.hcaptcha.com/siteverify",
    "recaptcha": "https://www.google.com/recaptcha/api/siteverify",
}
MOCK_TOKEN = "dev-pass"  # noqa: S105 - accepted only when CAPTCHA_PROVIDER=mock (never in production)


def verify(token: str | None, ip: str | None) -> None:
    settings = get_settings()
    provider = settings.captcha_provider
    if provider == "none":
        return
    if not token:
        raise CaptchaFailed("Please complete the captcha")
    if provider == "mock":
        if token != MOCK_TOKEN:
            raise CaptchaFailed("Captcha check failed")
        return
    try:
        response = httpx.post(
            VERIFY_URLS[provider],
            data={"secret": settings.captcha_secret_key, "response": token, "remoteip": ip or ""},
            timeout=5.0,
        )
        success = response.json().get("success") is True
    except (httpx.HTTPError, ValueError) as exc:
        raise CaptchaFailed("Captcha could not be verified. Please try again.") from exc
    if not success:
        raise CaptchaFailed("Captcha check failed")
