import logging

from sqlalchemy import text

from tests.conftest import PASSWORD, merchant_payload

REQ, VERIFY = "/api/v1/auth/otp/request", "/api/v1/auth/otp/verify"
MOBILE = "9876511111"


def register(make_client, staff, n=1, mobile=MOBILE):
    owner = {"full_name": "Owner Person", "email": f"owner{n}@m.example.com", "password": PASSWORD, "mobile": mobile}
    r = make_client(staff["maker"]).post("/api/v1/admin/merchants", json=merchant_payload(n, owner=owner))
    assert r.status_code == 201, r.text


def test_otp_sign_in_happy_path(make_client, staff):
    register(make_client, staff)
    c = make_client()
    issued = c.post(REQ, json={"mobile": MOBILE}).json()
    assert len(issued["dev_otp"]) == 6 and issued["expires_in"] == 300
    r = c.post(VERIFY, json={"challenge_id": issued["challenge_id"], "code": issued["dev_otp"]})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert c.get("/api/v1/auth/me").json()["user_type"] == "MERCHANT"


def test_merchant_password_login_is_rejected(make_client, staff):
    register(make_client, staff)
    response = make_client().post(
        "/api/v1/auth/login",
        json={"email": "owner1@m.example.com", "password": PASSWORD},
    )
    assert response.status_code == 401
    assert make_client("owner1@m.example.com").get("/api/v1/auth/me").json()["user_type"] == "MERCHANT"


def test_wrong_code_then_attempt_limit_locks_the_challenge(make_client, staff):
    register(make_client, staff)
    c = make_client()
    issued = c.post(REQ, json={"mobile": MOBILE}).json()
    wrong = "000000" if issued["dev_otp"] != "000000" else "111111"
    for _ in range(5):
        assert c.post(VERIFY, json={"challenge_id": issued["challenge_id"], "code": wrong}).status_code == 401
    r = c.post(VERIFY, json={"challenge_id": issued["challenge_id"], "code": issued["dev_otp"]})
    assert r.status_code == 401  # even the right code is refused now


def test_code_is_single_use(make_client, staff):
    register(make_client, staff)
    c = make_client()
    issued = c.post(REQ, json={"mobile": MOBILE}).json()
    payload = {"challenge_id": issued["challenge_id"], "code": issued["dev_otp"]}
    assert c.post(VERIFY, json=payload).status_code == 200
    assert make_client().post(VERIFY, json=payload).status_code == 401


def test_expired_code_rejected(make_client, staff, db):
    register(make_client, staff)
    c = make_client()
    issued = c.post(REQ, json={"mobile": MOBILE}).json()
    db.execute(text("UPDATE auth_challenges SET expires_at = now() - interval '1 second'"))
    db.commit()
    assert c.post(VERIFY, json={"challenge_id": issued["challenge_id"], "code": issued["dev_otp"]}).status_code == 401


def test_unknown_mobile_looks_the_same_and_cannot_sign_in(make_client, staff):
    register(make_client, staff)
    c = make_client()
    known = c.post(REQ, json={"mobile": MOBILE}).json()
    unknown = c.post(REQ, json={"mobile": "9000000000"})
    assert unknown.status_code == 200
    assert set(unknown.json()) == set(known)  # same shape; only a real user gets a dev code
    assert unknown.json()["dev_otp"] is None
    r = c.post(VERIFY, json={"challenge_id": unknown.json()["challenge_id"], "code": "123456"})
    assert r.status_code == 401


def test_resend_cooldown_and_hourly_limit(make_client, staff, settings):
    register(make_client, staff)
    c = make_client()
    assert c.post(REQ, json={"mobile": MOBILE}).status_code == 200
    assert c.post(REQ, json={"mobile": MOBILE}).status_code == 429  # cooldown
    settings(otp_resend_cooldown_seconds=0, otp_max_sends_per_hour=3)
    assert c.post(REQ, json={"mobile": MOBILE}).status_code == 200
    assert c.post(REQ, json={"mobile": MOBILE}).status_code == 200
    assert c.post(REQ, json={"mobile": MOBILE}).status_code == 429  # hourly cap reached


def test_per_ip_limit(make_client, settings):
    settings(otp_resend_cooldown_seconds=0, otp_max_sends_per_ip_hour=2)
    c = make_client()
    assert c.post(REQ, json={"mobile": "9000000001"}).status_code == 200
    assert c.post(REQ, json={"mobile": "9000000002"}).status_code == 200
    assert c.post(REQ, json={"mobile": "9000000003"}).status_code == 429


def test_admins_cannot_use_otp(make_client, staff, db):
    db.execute(text("UPDATE users SET mobile = '9123456789' WHERE email = :e"), {"e": staff["admin"]})
    db.commit()
    c = make_client()
    issued = c.post(REQ, json={"mobile": "9123456789"}).json()
    assert issued["dev_otp"] is None
    assert c.post(VERIFY, json={"challenge_id": issued["challenge_id"], "code": "123456"}).status_code == 401


def test_otp_can_be_switched_off(make_client, settings):
    settings(otp_login_enabled=False)
    assert make_client().post(REQ, json={"mobile": MOBILE}).status_code == 404
    assert make_client().get("/api/v1/auth/config").json()["otp_login_enabled"] is False


def test_invalid_mobile_format_rejected(make_client):
    assert make_client().post(REQ, json={"mobile": "12345"}).status_code == 422


def test_code_is_never_logged_or_stored_in_clear(make_client, staff, db, caplog):
    register(make_client, staff)
    with caplog.at_level(logging.DEBUG):
        issued = make_client().post(REQ, json={"mobile": MOBILE}).json()
    code = issued["dev_otp"]
    assert code not in caplog.text
    stored = db.execute(text("SELECT code_hash FROM auth_challenges")).scalars().all()
    assert all(code != h and len(h) == 64 for h in stored)
    audit = db.execute(text("SELECT meta::text FROM audit_logs WHERE action = 'auth.otp_requested'")).scalars().all()
    assert audit and all(code not in a for a in audit)


def test_duplicate_mobile_between_users_conflicts(make_client, staff):
    register(make_client, staff, 1)
    owner = {"full_name": "Other", "email": "owner2@m.example.com", "password": PASSWORD, "mobile": MOBILE}
    r = make_client(staff["maker"]).post("/api/v1/admin/merchants", json=merchant_payload(2, owner=owner))
    assert r.status_code == 409
