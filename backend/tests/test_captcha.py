import httpx

from app.modules.identity import captcha
from tests.conftest import PASSWORD

LOGIN = "/api/v1/auth/login"


def body(staff, token=None):
    d = {"email": staff["admin"], "password": PASSWORD}
    if token is not None:
        d["captcha_token"] = token
    return d


def test_captcha_off_needs_no_token(make_client, staff, settings):
    settings(captcha_provider="none")
    assert make_client().post(LOGIN, json=body(staff)).status_code == 200


def test_mock_captcha_blocks_missing_and_wrong_token(make_client, staff, settings):
    settings(captcha_provider="mock")
    c = make_client()
    for token in (None, "nope"):
        r = c.post(LOGIN, json=body(staff, token))
        assert r.status_code == 400 and r.json()["error"]["code"] == "captcha_failed"
    assert c.post(LOGIN, json=body(staff, "dev-pass")).status_code == 200


def test_captcha_is_checked_before_the_password(make_client, staff, settings, db):
    from sqlalchemy import text

    settings(captcha_provider="mock")
    c = make_client()
    c.post(LOGIN, json={"email": staff["admin"], "password": "wrong-password-1"})  # no token -> rejected early
    assert db.execute(text("SELECT count(*) FROM login_attempts")).scalar() == 0  # bots cannot burn the lockout


def test_captcha_also_guards_otp_request(make_client, settings):
    settings(captcha_provider="mock")
    r = make_client().post("/api/v1/auth/otp/request", json={"mobile": "9876500001"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "captcha_failed"


class FakeResponse:
    def __init__(self, ok):
        self.ok = ok

    def json(self):
        return {"success": self.ok}


def test_real_provider_verification_and_fail_closed(make_client, staff, settings, monkeypatch):
    settings(captcha_provider="turnstile", captcha_site_key="site", captcha_secret_key="secret")
    seen = {}

    def fake_post(url, data, timeout):
        seen.update(url=url, data=data)
        return FakeResponse(data["response"] == "good")

    monkeypatch.setattr(captcha.httpx, "post", fake_post)
    c = make_client()
    assert c.post(LOGIN, json=body(staff, "good")).status_code == 200
    assert "turnstile" in seen["url"] and seen["data"]["secret"] == "secret"
    assert c.post(LOGIN, json=body(staff, "bad")).status_code == 400

    def boom(url, data, timeout):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(captcha.httpx, "post", boom)
    assert c.post(LOGIN, json=body(staff, "good")).status_code == 400  # provider unreachable -> reject


def test_public_config_never_exposes_the_secret(make_client, settings):
    settings(captcha_provider="hcaptcha", captcha_site_key="pub-key", captcha_secret_key="top-secret")
    data = make_client().get("/api/v1/auth/config").json()
    assert data["captcha"] == {"provider": "hcaptcha", "site_key": "pub-key"}
    assert "top-secret" not in str(data)
