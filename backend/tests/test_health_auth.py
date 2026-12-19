from sqlalchemy.orm import Session

from tests.conftest import PASSWORD


def test_health(make_client):
    c = make_client()
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/health/ready").json() == {"status": "ready"}


def test_login_me_logout(make_client, staff):
    c = make_client(staff["admin"])
    me = c.get("/api/v1/auth/me").json()
    assert me["email"] == staff["admin"] and "merchants:read" in me["permissions"]
    assert c.post("/api/v1/auth/logout").status_code == 204
    assert c.get("/api/v1/auth/me").status_code == 401  # session revoked server-side


def test_wrong_password_and_unknown_user_look_identical(make_client, staff):
    c = make_client()
    a = c.post("/api/v1/auth/login", json={"email": staff["admin"], "password": "wrong-password-1"})
    b = c.post("/api/v1/auth/login", json={"email": "nobody@t.example.com", "password": "wrong-password-1"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_lockout_after_repeated_failures(make_client, staff):
    c = make_client()
    for _ in range(5):
        assert (
            c.post("/api/v1/auth/login", json={"email": staff["admin"], "password": "bad-password-1"}).status_code
            == 401
        )
    r = c.post("/api/v1/auth/login", json={"email": staff["admin"], "password": PASSWORD})
    assert r.status_code == 429  # even the right password is refused while locked


def test_unauthenticated_requests_rejected(make_client):
    c = make_client()
    assert c.get("/api/v1/admin/merchants").status_code == 401
    assert c.get("/api/v1/auth/me").status_code == 401


def test_cookie_auth_requires_csrf_header_for_writes(make_client, staff):
    c = make_client(staff["admin"])
    c.headers.pop("X-Requested-With")
    r = c.post("/api/v1/auth/logout")
    assert r.status_code == 403
    assert c.get("/api/v1/auth/me").status_code == 200  # reads are unaffected


def test_expired_session_rejected(make_client, staff, db: Session):
    from sqlalchemy import text

    c = make_client(staff["admin"])
    db.execute(text("UPDATE sessions SET expires_at = now() - interval '1 minute'"))
    db.commit()
    assert c.get("/api/v1/auth/me").status_code == 401
