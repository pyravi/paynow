import uuid

from app.db.session import SessionLocal
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerAccount
from tests.conftest import PASSWORD, merchant_payload


def register(make_client, staff, n):
    r = make_client(staff["maker"]).post("/api/v1/admin/merchants", json=merchant_payload(n))
    assert r.status_code == 201, r.text
    return r.json()


def credit_wallet(merchant_id, paise, key):
    with SessionLocal() as db:
        acct = db.query(LedgerAccount).filter_by(merchant_id=uuid.UUID(merchant_id)).one()
        clearing = ledger.system_account(db, "SYS:FUNDING_CLEARING")
        txn = ledger.post_transaction(
            db,
            kind="FUNDING_CREDIT",
            idempotency_key=key,
            reference_type="TEST",
            reference_id=key,
            description="Test credit",
            lines=[ledger.debit(clearing.id, paise), ledger.credit(acct.id, paise)],
        )
        db.commit()
        return str(txn.id)


def test_new_merchants_get_a_wallet_automatically(make_client, staff):
    m = register(make_client, staff, 1)
    with SessionLocal() as db:
        acct = db.query(LedgerAccount).filter_by(merchant_id=uuid.UUID(m["id"])).one()
        assert acct.account_type == "LIABILITY" and acct.allow_negative is False
    owner = make_client("owner1@m.example.com")
    assert owner.get("/api/v1/merchant/ledger/balance").json() == {
        "posted_paise": 0,
        "reserved_paise": 0,
        "available_paise": 0,
    }


def test_merchant_sees_own_balance_and_statement_with_running_balance(make_client, staff):
    m = register(make_client, staff, 1)
    credit_wallet(m["id"], 12_345, "k1")
    credit_wallet(m["id"], 100, "k2")
    owner = make_client("owner1@m.example.com")
    assert owner.get("/api/v1/merchant/ledger/balance").json()["available_paise"] == 12_445
    page = owner.get("/api/v1/merchant/ledger/statement").json()
    assert page["total"] == 2 and page["balance"]["posted_paise"] == 12_445
    newest, oldest = page["items"]
    assert (oldest["amount_paise"], oldest["balance_after_paise"], oldest["direction"]) == (12_345, 12_345, "CREDIT")
    assert (newest["amount_paise"], newest["balance_after_paise"]) == (100, 12_445)


def test_a_merchant_can_never_see_another_merchants_ledger(make_client, staff):
    a, b = register(make_client, staff, 1), register(make_client, staff, 2)
    credit_wallet(a["id"], 5_000, "a1")
    credit_wallet(b["id"], 9_999, "b1")
    owner_a = make_client("owner1@m.example.com")
    # the statement endpoint takes no account or merchant id, and ignores attempts to pass one
    r = owner_a.get(
        "/api/v1/merchant/ledger/statement", params={"merchant_id": b["id"], "account_id": str(uuid.uuid4())}
    )
    assert r.status_code == 200 and r.json()["balance"]["posted_paise"] == 5_000
    assert all(row["amount_paise"] == 5_000 for row in r.json()["items"])


def test_merchants_cannot_use_admin_ledger_endpoints(make_client, staff):
    register(make_client, staff, 1)
    owner = make_client("owner1@m.example.com")
    for path in ("accounts", "transactions", "integrity"):
        assert owner.get(f"/api/v1/admin/ledger/{path}").status_code == 403
    assert owner.get(f"/api/v1/admin/ledger/transactions/{uuid.uuid4()}").status_code == 403


def test_admins_cannot_use_the_merchant_wallet_endpoints(make_client, staff):
    assert make_client(staff["admin"]).get("/api/v1/merchant/ledger/balance").status_code == 403
    assert make_client().get("/api/v1/merchant/ledger/balance").status_code == 401
    assert make_client().get("/api/v1/admin/ledger/accounts").status_code == 401


def test_admin_ledger_explorer(make_client, staff):
    m = register(make_client, staff, 1)
    txn_id = credit_wallet(m["id"], 20_000, "x1")
    admin = make_client(staff["checker"])
    accounts = admin.get("/api/v1/admin/ledger/accounts").json()
    codes = {a["code"] for a in accounts["items"]}
    assert "SYS:FUNDING_CLEARING" in codes and f"MERCHANT:{m['id']}" in codes
    mine = admin.get("/api/v1/admin/ledger/accounts", params={"q": m["code"]}).json()
    assert mine["total"] == 1 and mine["items"][0]["posted_paise"] == 20_000
    detail = admin.get(f"/api/v1/admin/ledger/transactions/{txn_id}").json()
    assert {e["direction"] for e in detail["entries"]} == {"DEBIT", "CREDIT"} and detail["kind"] == "FUNDING_CREDIT"
    listed = admin.get("/api/v1/admin/ledger/transactions", params={"account_id": mine["items"][0]["id"]}).json()
    assert listed["total"] == 1
    assert admin.get(f"/api/v1/admin/ledger/transactions/{uuid.uuid4()}").status_code == 404


def test_integrity_report_is_clean(make_client, staff):
    m = register(make_client, staff, 1)
    credit_wallet(m["id"], 777, "i1")
    rep = make_client(staff["admin"]).get("/api/v1/admin/ledger/integrity").json()
    assert rep["balanced"] is True and rep["projection_mismatches"] == 0
    assert rep["total_debits_paise"] == rep["total_credits_paise"] == 777


def test_there_is_no_http_endpoint_that_moves_money_yet(make_client, staff):
    admin = make_client(staff["admin"])
    for method, path in [
        ("post", "/api/v1/admin/ledger/transactions"),
        ("put", "/api/v1/admin/ledger/accounts"),
        ("post", "/api/v1/merchant/ledger/credit"),
        ("delete", "/api/v1/admin/ledger/transactions"),
    ]:
        call = getattr(admin, method)
        resp = call(path) if method == "delete" else call(path, json={})
        assert resp.status_code in (404, 405)
    assert PASSWORD  # (keeps the shared import used)
