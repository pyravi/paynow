from tests.conftest import PASSWORD, merchant_payload


def create(client, n=1, **over):
    r = client.post("/api/v1/admin/merchants", json=merchant_payload(n, **over))
    assert r.status_code == 201, r.text
    return r.json()


def test_maker_creates_merchant_pending_with_code(make_client, staff):
    m = create(make_client(staff["maker"]))
    assert m["status"] == "PENDING" and m["code"].startswith("MRC")
    assert m["profile"]["city"] == "Delhi"


def test_owner_user_can_log_in_after_registration(make_client, staff):
    create(make_client(staff["maker"]))
    owner = make_client("owner1@m.example.com")
    assert owner.get("/api/v1/auth/me").json()["user_type"] == "MERCHANT"


def test_duplicate_merchant_email_conflict(make_client, staff):
    c = make_client(staff["maker"])
    create(c, 1)
    r = c.post("/api/v1/admin/merchants", json=merchant_payload(2, email="MERCHANT1@m.example.com"))
    assert r.status_code == 409


def test_failed_registration_rolls_back_everything(make_client, staff, db):
    from sqlalchemy import text

    c = make_client(staff["maker"])
    create(c, 1)
    # new merchant email, but the owner email already exists -> owner insert fails after merchant insert
    r = c.post(
        "/api/v1/admin/merchants",
        json=merchant_payload(
            2,
            owner={
                "full_name": "Dup",
                "email": "owner1@m.example.com",
                "mobile": "9876501001",
                "password": PASSWORD,
            },
        ),
    )
    assert r.status_code == 409
    assert db.execute(text("SELECT count(*) FROM merchants")).scalar() == 1
    assert db.execute(text("SELECT count(*) FROM audit_logs WHERE action='merchant.created'")).scalar() == 1


def test_validation_rules(make_client, staff):
    c = make_client(staff["maker"])
    assert c.post("/api/v1/admin/merchants", json=merchant_payload(1, mobile="12345")).status_code == 422
    weak = merchant_payload(
        1,
        owner={"full_name": "X Y", "email": "o@m.example.com", "mobile": "9876501001", "password": "short"},
    )
    assert c.post("/api/v1/admin/merchants", json=weak).status_code == 422


def test_search_filter_and_pagination(make_client, staff):
    c = make_client(staff["maker"])
    for n in (1, 2, 3):
        create(c, n)
    page = c.get("/api/v1/admin/merchants", params={"page_size": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    hit = c.get("/api/v1/admin/merchants", params={"q": "Shop 2"}).json()
    assert hit["total"] == 1 and hit["items"][0]["trade_name"] == "Test Shop 2"
    assert c.get("/api/v1/admin/merchants", params={"q": "%"}).json()["total"] == 0  # wildcard is escaped
    assert c.get("/api/v1/admin/merchants", params={"status": "ACTIVE"}).json()["total"] == 0


def test_update_merchant(make_client, staff):
    c = make_client(staff["maker"])
    m = create(c)
    r = c.patch(f"/api/v1/admin/merchants/{m['id']}", json={"trade_name": "Renamed", "profile": {"city": "Jaipur"}})
    assert r.status_code == 200
    body = r.json()
    assert body["trade_name"] == "Renamed" and body["profile"]["city"] == "Jaipur"
    assert body["profile"]["pincode"] == "110001"  # untouched fields preserved


def test_maker_checker_split_on_status(make_client, staff):
    maker, checker = make_client(staff["maker"]), make_client(staff["checker"])
    m = create(maker)
    url = f"/api/v1/admin/merchants/{m['id']}/status"
    assert maker.post(url, json={"status": "ACTIVE"}).status_code == 403
    assert checker.post(url, json={"status": "ACTIVE"}).json()["status"] == "ACTIVE"
    assert checker.patch(f"/api/v1/admin/merchants/{m['id']}", json={"trade_name": "x y"}).status_code == 403
    assert checker.post("/api/v1/admin/merchants", json=merchant_payload(2)).status_code == 403


def test_status_lifecycle_rules(make_client, staff):
    maker, checker = make_client(staff["maker"]), make_client(staff["checker"])
    m = create(maker)
    url = f"/api/v1/admin/merchants/{m['id']}/status"
    assert (
        checker.post(url, json={"status": "SUSPENDED", "reason": "x"}).status_code == 409
    )  # PENDING -> SUSPENDED not allowed
    assert checker.post(url, json={"status": "ACTIVE"}).status_code == 200
    assert checker.post(url, json={"status": "SUSPENDED"}).status_code == 409  # reason required
    assert checker.post(url, json={"status": "SUSPENDED", "reason": "Risk review"}).status_code == 200
    assert checker.post(url, json={"status": "CLOSED", "reason": "Requested"}).status_code == 200
    assert checker.post(url, json={"status": "ACTIVE"}).status_code == 409  # CLOSED is terminal


def test_merchant_user_blocked_from_every_admin_endpoint(make_client, staff):
    m = create(make_client(staff["maker"]))
    owner = make_client("owner1@m.example.com")
    assert owner.get("/api/v1/admin/merchants").status_code == 403
    assert owner.get("/api/v1/admin/merchants/stats").status_code == 403
    assert owner.post("/api/v1/admin/merchants", json=merchant_payload(2)).status_code == 403
    assert owner.patch(f"/api/v1/admin/merchants/{m['id']}", json={"trade_name": "Hack"}).status_code == 403
    assert owner.post(f"/api/v1/admin/merchants/{m['id']}/status", json={"status": "ACTIVE"}).status_code == 403
    assert owner.get("/api/v1/admin/audit-logs").status_code == 403


def test_admin_user_blocked_from_merchant_self_service(make_client, staff):
    assert make_client(staff["admin"]).get("/api/v1/merchant/profile").status_code == 403


def test_stats(make_client, staff):
    c = make_client(staff["admin"])
    create(make_client(staff["maker"]), 1)
    assert c.get("/api/v1/admin/merchants/stats").json() == {"total": 1, "by_status": {"PENDING": 1}}


def test_owner_without_password_signs_in_by_mobile_otp(make_client, staff, settings):
    settings(otp_dev_echo=True)
    body = merchant_payload(7, owner={"full_name": "Otp Owner", "email": "otp7@m.example.com", "mobile": "9876511117"})
    r = make_client(staff["maker"]).post("/api/v1/admin/merchants", json=body)
    assert r.status_code == 201, r.text
    c = make_client()
    # nobody knows a password, so password sign-in cannot work
    assert (
        c.post("/api/v1/auth/login", json={"email": "otp7@m.example.com", "password": "anything-at-all-1"}).status_code
        == 401
    )
    req = c.post("/api/v1/auth/otp/request", json={"mobile": "9876511117"})
    assert req.status_code == 200, req.text
    code = req.json()["dev_otp"]
    ok = c.post("/api/v1/auth/otp/verify", json={"challenge_id": req.json()["challenge_id"], "code": code})
    assert ok.status_code == 200 and c.get("/api/v1/auth/me").json()["user_type"] == "MERCHANT"


def test_owner_needs_mobile_even_with_password(make_client, staff):
    body = merchant_payload(
        8,
        owner={"full_name": "No Mobile", "email": "nm8@m.example.com", "password": PASSWORD},
    )
    assert make_client(staff["maker"]).post("/api/v1/admin/merchants", json=body).status_code == 422
