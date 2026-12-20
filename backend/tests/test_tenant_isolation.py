from tests.conftest import merchant_payload


def register(make_client, staff, n):
    maker = make_client(staff["maker"])
    r = maker.post("/api/v1/admin/merchants", json=merchant_payload(n))
    assert r.status_code == 201, r.text
    return r.json(), make_client(f"owner{n}@m.example.com")


def test_cross_merchant_read_is_hidden_as_404(make_client, staff):
    a, owner_a = register(make_client, staff, 1)
    b, owner_b = register(make_client, staff, 2)
    assert owner_a.get(f"/api/v1/merchants/{a['id']}").status_code == 200
    assert owner_a.get(f"/api/v1/merchants/{b['id']}").status_code == 404
    assert owner_b.get(f"/api/v1/merchants/{a['id']}").status_code == 404


def test_admin_with_permission_can_read_any_merchant(make_client, staff):
    a, _ = register(make_client, staff, 1)
    assert make_client(staff["maker"]).get(f"/api/v1/merchants/{a['id']}").status_code == 200


def test_profile_endpoints_only_touch_own_merchant(make_client, staff):
    a, owner_a = register(make_client, staff, 1)
    b, owner_b = register(make_client, staff, 2)
    assert owner_a.get("/api/v1/merchant/profile").json()["id"] == a["id"]
    r = owner_a.patch("/api/v1/merchant/profile", json={"city": "Pune", "pincode": "411001"})
    assert r.status_code == 200 and r.json()["profile"]["city"] == "Pune"
    assert owner_b.get("/api/v1/merchant/profile").json()["profile"]["city"] == "Delhi"


def test_merchant_cannot_change_status_fields_via_profile_patch(make_client, staff):
    a, owner = register(make_client, staff, 1)
    owner.patch("/api/v1/merchant/profile", json={"status": "ACTIVE", "legal_name": "Hacked"})
    assert owner.get("/api/v1/merchant/profile").json()["status"] == "PENDING"
    assert owner.get("/api/v1/merchant/profile").json()["legal_name"] != "Hacked"


def test_staff_role_cannot_edit_profile(make_client, staff, db):
    from app.modules.identity import service as identity
    from app.modules.merchants.models import MerchantUser
    from tests.conftest import PASSWORD

    a, _ = register(make_client, staff, 1)
    user = identity.create_user(
        db,
        email="staff1@m.example.com",
        full_name="Staff One",
        mobile="9876502001",
        password=PASSWORD,
        user_type="MERCHANT",
        role_codes=["MERCHANT_STAFF"],
    )
    db.add(MerchantUser(merchant_id=a["id"], user_id=user.id, member_role="STAFF"))
    db.commit()
    c = make_client("staff1@m.example.com")
    assert c.get("/api/v1/merchant/profile").status_code == 200
    assert c.patch("/api/v1/merchant/profile", json={"city": "X"}).status_code == 403
