import json
import uuid
from datetime import date
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.bbps.provider import MockBbpsProvider, ProviderTimeout, mock_webhook_signature
from app.modules.bbps import service as bbps_service
from app.modules.bbps.models import BillFetch
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerTransaction
from tests.conftest import PASSWORD, merchant_payload


def register_approved_merchant(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> tuple[dict[str, Any], TestClient]:
    settings(evidence_storage_dir=str(tmp_path / "evidence"))
    maker = make_client(staff["maker"])
    response = maker.post("/api/v1/admin/merchants", json=merchant_payload(91))
    assert response.status_code == 201, response.text
    merchant: dict[str, Any] = response.json()

    checker = make_client(staff["checker"])
    response = checker.post(f"/api/v1/admin/merchants/{merchant['id']}/status", json={"status": "ACTIVE"})
    assert response.status_code == 200, response.text
    owner = make_client("owner91@m.example.com", password=PASSWORD)

    response = owner.post("/api/v1/merchant/kyc", json={"pan": "ABCDE1234F", "gstin": None})
    assert response.status_code == 200, response.text
    case = response.json()
    for document_type in ("PAN_CARD", "BUSINESS_PROOF"):
        response = owner.post(
            f"/api/v1/merchant/kyc/{case['id']}/evidence",
            data={"document_type": document_type},
            files={
                "file": (
                    f"{document_type}.pdf",
                    b"%PDF-1.4\nSprint 5 test document",
                    "application/pdf",
                )
            },
        )
        assert response.status_code == 201, response.text
    response = owner.post(f"/api/v1/merchant/kyc/{case['id']}/submit", json={"consent": True})
    assert response.status_code == 200, response.text
    response = checker.post(
        f"/api/v1/admin/kyc/cases/{case['id']}/review",
        json={"decision": "APPROVED"},
    )
    assert response.status_code == 200, response.text

    wallet = ledger.ensure_merchant_account(db, uuid.UUID(merchant["id"]))
    clearing = ledger.system_account(db, "SYS:FUNDING_CLEARING")
    ledger.post_transaction(
        db,
        kind="TEST_FUNDING",
        idempotency_key=f"test-funding:{merchant['id']}",
        reference_type="TEST",
        reference_id=merchant["id"],
        lines=[ledger.debit(clearing.id, 500_000), ledger.credit(wallet.id, 500_000)],
    )
    db.commit()
    return merchant, owner


def fetch_bill(owner: TestClient, customer_reference: str = "CUST-123456") -> dict[str, Any]:
    response = owner.post(
        "/api/v1/merchant/bbps/bill-fetches",
        json={"biller_code": "MOCK-ELECTRICITY", "customer_reference": customer_reference},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_payment_commission_idempotency_refund_and_dispute(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> None:
    _, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)
    admin = make_client(staff["admin"])
    response = admin.put(
        "/api/v1/admin/commissions/rates/MOCK-ELECTRICITY",
        json={"rate_bps": 250},
    )
    assert response.status_code == 200, response.text

    bill = fetch_bill(owner)
    stored_bill = db.scalar(select(BillFetch).where(BillFetch.id == uuid.UUID(bill["id"])))
    assert stored_bill is not None and "CUST-123456" not in stored_bill.customer_reference_hash
    payment_body = {
        "bill_fetch_id": bill["id"],
        "customer_reference": "CUST-123456",
        "idempotency_key": "sprint56-payment-001",
    }
    response = owner.post("/api/v1/merchant/bbps/payments", json=payment_body)
    assert response.status_code == 201, response.text
    payment = response.json()
    assert payment["status"] == "SUCCEEDED"
    assert payment["amount_paise"] == 124_000
    assert payment["commission_bps"] == 250
    assert payment["commission_paise"] == 3_100

    replay = owner.post("/api/v1/merchant/bbps/payments", json=payment_body)
    assert replay.status_code == 201
    assert replay.json()["id"] == payment["id"]
    balance = owner.get("/api/v1/merchant/ledger/balance").json()
    assert balance["posted_paise"] == 379_100
    assert balance["reserved_paise"] == 0

    refund = owner.post(
        f"/api/v1/merchant/bbps/payments/{payment['id']}/refund-requests",
        json={"reason": "Customer requested a bill refund"},
    )
    assert refund.status_code == 201, refund.text
    checker = make_client(staff["checker"])
    approved = checker.post(f"/api/v1/admin/refunds/{refund.json()['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert owner.get("/api/v1/merchant/ledger/balance").json()["posted_paise"] == 500_000

    dispute = owner.post(
        "/api/v1/merchant/disputes",
        json={"payment_id": payment["id"], "reason": "Need help with the resolved refund"},
    )
    assert dispute.status_code == 201, dispute.text
    reviewed = checker.post(
        f"/api/v1/admin/disputes/{dispute.json()['id']}/review",
        json={"decision": "RESOLVED", "note": "Recorded for tracking only"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "RESOLVED"
    assert owner.get("/api/v1/merchant/ledger/balance").json()["posted_paise"] == 500_000


def test_uncertain_payment_stays_held_until_signed_webhook(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
    monkeypatch,
) -> None:  # type: ignore[no-untyped-def]
    _, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)

    class TimeoutProvider(MockBbpsProvider):
        def pay(self, payment_id, biller_code, customer_reference, bill_reference, amount_paise):  # type: ignore[no-untyped-def]
            del payment_id, biller_code, customer_reference, bill_reference, amount_paise
            raise ProviderTimeout

    monkeypatch.setattr(bbps_service, "get_provider", lambda _: TimeoutProvider())
    bill = fetch_bill(owner)
    response = owner.post(
        "/api/v1/merchant/bbps/payments",
        json={
            "bill_fetch_id": bill["id"],
            "customer_reference": "CUST-123456",
            "idempotency_key": "sprint56-uncertain-payment",
        },
    )
    assert response.status_code == 201, response.text
    payment = response.json()
    assert payment["status"] == "UNKNOWN"
    balance = owner.get("/api/v1/merchant/ledger/balance").json()
    assert balance["posted_paise"] == 500_000
    assert balance["reserved_paise"] == 124_000
    assert balance["available_paise"] == 376_000

    event = {
        "event_id": "mock-event-001",
        "payment_id": payment["id"],
        "status": "SUCCESS",
        "amount_paise": 124_000,
        "provider_reference": "MOCK-WEBHOOK-REF-001",
    }
    payload = json.dumps(event, separators=(",", ":")).encode()
    signature = mock_webhook_signature(payload)
    webhook = make_client().post(
        "/api/v1/provider/webhooks/mock",
        content=payload,
        headers={"Content-Type": "application/json", "X-BBPS-Signature": signature},
    )
    assert webhook.status_code == 200, webhook.text
    assert webhook.json()["status"] == "SUCCEEDED"
    duplicate = make_client().post(
        "/api/v1/provider/webhooks/mock",
        content=payload,
        headers={"Content-Type": "application/json", "X-BBPS-Signature": signature},
    )
    assert duplicate.status_code == 200, duplicate.text
    assert owner.get("/api/v1/merchant/ledger/balance").json()["reserved_paise"] == 0
    assert (
        db.scalar(select(LedgerTransaction).where(LedgerTransaction.idempotency_key == f"bbps-payment:{payment['id']}"))
        is not None
    )


def test_settlement_checker_and_reconciliation_are_ledger_safe(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> None:
    _, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)
    bill = fetch_bill(owner)
    response = owner.post(
        "/api/v1/merchant/bbps/payments",
        json={
            "bill_fetch_id": bill["id"],
            "customer_reference": "CUST-123456",
            "idempotency_key": "sprint56-settlement-payment",
        },
    )
    assert response.status_code == 201, response.text
    payment = response.json()
    empty_period = owner.get(
        "/api/v1/merchant/ledger/statement",
        params={"start_date": "2100-01-01"},
    )
    assert empty_period.status_code == 200 and empty_period.json()["items"] == []
    invalid_period = owner.get(
        "/api/v1/merchant/ledger/statement",
        params={"start_date": "2100-01-01", "end_date": "2000-01-01"},
    )
    assert invalid_period.status_code == 409
    statement_csv = owner.get("/api/v1/merchant/ledger/statement/export")
    assert statement_csv.status_code == 200
    assert statement_csv.headers["content-type"].startswith("text/csv")
    assert "BILL_PAYMENT" in statement_csv.text
    assert payment["ledger_transaction_id"] in statement_csv.text

    admin = make_client(staff["admin"])
    settlement = admin.post(
        "/api/v1/admin/settlements",
        json={"amount_paise": 50_000, "idempotency_key": "sprint56-settlement-001"},
    )
    assert settlement.status_code == 201, settlement.text
    replay = admin.post(
        "/api/v1/admin/settlements",
        json={"amount_paise": 50_000, "idempotency_key": "sprint56-settlement-001"},
    )
    assert replay.status_code == 201 and replay.json()["id"] == settlement.json()["id"]
    overbooked = admin.post(
        "/api/v1/admin/settlements",
        json={"amount_paise": 75_000, "idempotency_key": "sprint56-settlement-002"},
    )
    assert overbooked.status_code == 409
    self_review = admin.post(
        f"/api/v1/admin/settlements/{settlement.json()['id']}/confirm",
        json={"bank_utr": "BANKREF987654"},
    )
    assert self_review.status_code == 403
    checker = make_client(staff["checker"])
    confirmed = checker.post(
        f"/api/v1/admin/settlements/{settlement.json()['id']}/confirm",
        json={"bank_utr": "BANKREF987654"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "SETTLED"

    statement = (
        "provider_reference,status,amount,transaction_date\n"
        f"{payment['provider_reference']},SUCCESS,1240.00,{date.today().isoformat()}\n"
    ).encode()
    imported = make_client(staff["maker"]).post(
        "/api/v1/admin/reconciliation/imports",
        files={"file": ("provider.csv", statement, "text/csv")},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["exception_count"] == 0
    lines = make_client(staff["checker"]).get(f"/api/v1/admin/reconciliation/runs/{imported.json()['id']}/lines")
    assert lines.status_code == 200
    assert lines.json()["items"][0]["result"] == "MATCHED"

    mismatch = statement.replace(b"SUCCESS", b"FAILED")
    mismatch_import = make_client(staff["maker"]).post(
        "/api/v1/admin/reconciliation/imports",
        files={"file": ("provider-mismatch.csv", mismatch, "text/csv")},
    )
    assert mismatch_import.status_code == 201, mismatch_import.text
    assert mismatch_import.json()["exception_count"] == 1
    assert owner.get("/api/v1/merchant/ledger/balance").json()["posted_paise"] == 376_000


def test_admin_billers_access_provider_modes_and_operational_reports(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> None:
    _, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)
    admin = make_client(staff["admin"])

    billers = admin.get("/api/v1/admin/bbps/billers")
    assert billers.status_code == 200
    electricity = next(item for item in billers.json() if item["code"] == "MOCK-ELECTRICITY")
    assert electricity["enabled"] is True
    disabled_biller = admin.patch(
        "/api/v1/admin/bbps/billers/MOCK-ELECTRICITY",
        json={"enabled": False},
    )
    assert disabled_biller.status_code == 200 and disabled_biller.json()["enabled"] is False
    merchant_billers = owner.get("/api/v1/merchant/bbps/billers")
    assert merchant_billers.status_code == 200
    assert all(item["code"] != "MOCK-ELECTRICITY" for item in merchant_billers.json())
    admin.patch("/api/v1/admin/bbps/billers/MOCK-ELECTRICITY", json={"enabled": True})

    provider = admin.get("/api/v1/admin/providers/config")
    assert provider.status_code == 200
    disabled_provider = admin.put("/api/v1/admin/providers/config", json={"mode": "disabled"})
    assert disabled_provider.status_code == 200 and disabled_provider.json()["mode"] == "disabled"
    assert owner.get("/api/v1/merchant/bbps/categories").status_code == 409
    assert admin.put("/api/v1/admin/providers/config", json={"mode": "mock"}).status_code == 200

    roles_response = admin.get("/api/v1/admin/access/roles")
    assert roles_response.status_code == 200
    super_admin_role = next(role for role in roles_response.json() if role["code"] == "SUPER_ADMIN")
    assert "access:manage" in super_admin_role["permission_codes"]
    maker_role = next(role for role in roles_response.json() if role["code"] == "OPS_MAKER")
    protected_permissions = [*maker_role["permission_codes"], "access:manage"]
    assert (
        admin.put(
            f"/api/v1/admin/access/roles/{maker_role['id']}/permissions",
            json={"permission_codes": protected_permissions},
        ).status_code
        == 409
    )
    assert make_client(staff["maker"]).get("/api/v1/admin/access/roles").status_code == 403
    admin_users = admin.get("/api/v1/admin/access/users?page_size=100")
    assert admin_users.status_code == 200
    maker = next(user for user in admin_users.json()["items"] if user["email"] == staff["maker"])
    assert (
        admin.put(
            f"/api/v1/admin/access/users/{maker['id']}/roles",
            json={"role_codes": ["MERCHANT_OWNER"]},
        ).status_code
        == 409
    )

    report_date = date.today().isoformat()
    report = admin.get(
        "/api/v1/admin/reports/operations",
        params={"start_date": report_date, "end_date": report_date},
    )
    assert report.status_code == 200, report.text
    assert report.json()["payments"]["total"] == 0
    too_wide = admin.get(
        "/api/v1/admin/reports/operations",
        params={"start_date": "2020-01-01", "end_date": "2021-01-02"},
    )
    assert too_wide.status_code == 409
    export = admin.get(
        "/api/v1/admin/reports/operations/export",
        params={"start_date": report_date, "end_date": report_date},
    )
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert "payments.total,0" in export.text
