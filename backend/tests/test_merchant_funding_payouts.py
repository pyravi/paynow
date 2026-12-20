from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.ledger import queries
from app.modules.payouts.models import MerchantPayoutRequest
from tests.test_sprint5_6 import register_approved_merchant


def test_funding_evidence_is_required_before_match_and_admin_can_review(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> None:
    merchant, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)
    request = owner.post(
        "/api/v1/merchant/funding-requests",
        json={"amount_rupees": "123.45", "utr": "FUNDING12345"},
    )
    assert request.status_code == 201, request.text
    funding = request.json()

    statement = make_client(staff["maker"]).post(
        "/api/v1/admin/funding/statement-imports",
        files={
            "file": (
                "statement.csv",
                b"transaction_date,amount,utr,description\n2026-12-20,123.45,FUNDING12345,Merchant transfer\n",
                "text/csv",
            )
        },
    )
    assert statement.status_code == 201, statement.text
    lines = make_client(staff["maker"]).get(
        "/api/v1/admin/funding/statement-lines",
        params={"status": "UNMATCHED"},
    )
    line = next(item for item in lines.json()["items"] if item["utr"] == "FUNDING12345")

    match_path = "/api/v1/admin/funding/matches"
    payload = {"funding_request_id": funding["id"], "statement_line_id": line["id"]}
    assert make_client(staff["maker"]).post(match_path, json=payload).status_code == 409

    evidence = owner.post(
        f"/api/v1/merchant/funding-requests/{funding['id']}/evidence",
        files={"file": ("receipt.pdf", b"%PDF-1.4\nPayment receipt", "application/pdf")},
    )
    assert evidence.status_code == 201, evidence.text
    assert evidence.json()["evidence_filename"] == "receipt.pdf"
    download = make_client(staff["maker"]).get(f"/api/v1/admin/funding/requests/{funding['id']}/evidence")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")

    matched = make_client(staff["maker"]).post(match_path, json=payload)
    assert matched.status_code == 200, matched.text
    approved = make_client(staff["checker"]).post(f"/api/v1/admin/funding/requests/{funding['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert queries.merchant_balance(db, UUID(merchant["id"]))[1].posted_paise == 512_345


def test_merchant_payout_reserves_wallet_and_posts_only_after_distinct_checker_confirmation(
    make_client: Any,
    staff: dict[str, str],
    settings: Any,
    tmp_path: Any,
    db: Session,
) -> None:
    merchant, owner = register_approved_merchant(make_client, staff, settings, tmp_path, db)
    payload = {
        "amount_rupees": "100.00",
        "beneficiary_name": "Test Owner",
        "account_number": "123456789012",
        "ifsc": "HDFC0001234",
        "idempotency_key": "test-payout-request-001",
    }
    created = owner.post("/api/v1/merchant/payouts", json=payload)
    assert created.status_code == 201, created.text
    payout = created.json()
    assert payout["status"] == "PENDING"
    assert payout["account_last4"] == "9012"
    assert payload["account_number"] not in str(payout)

    saved = db.scalar(select(MerchantPayoutRequest).where(MerchantPayoutRequest.id == payout["id"]))
    assert saved is not None
    assert saved.account_number_encrypted != payload["account_number"]
    assert saved.account_last4 == "9012"

    balance = owner.get("/api/v1/merchant/ledger/balance").json()
    assert balance == {"posted_paise": 500_000, "reserved_paise": 10_000, "available_paise": 490_000}
    assert make_client(staff["maker"]).get(f"/api/v1/admin/payouts/{payout['id']}/beneficiary").status_code == 403
    beneficiary = make_client(staff["checker"]).get(f"/api/v1/admin/payouts/{payout['id']}/beneficiary")
    assert beneficiary.status_code == 200, beneficiary.text
    assert beneficiary.json()["account_number"] == payload["account_number"]

    checker = make_client(staff["checker"])
    approved = checker.post(f"/api/v1/admin/payouts/{payout['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    same_checker = checker.post(
        f"/api/v1/admin/payouts/{payout['id']}/paid",
        json={"bank_utr": "BANKUTR12345"},
    )
    assert same_checker.status_code == 403

    admin = make_client(staff["admin"])
    paid = admin.post(
        f"/api/v1/admin/payouts/{payout['id']}/paid",
        json={"bank_utr": "BANKUTR12345"},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "PAID"
    assert paid.json()["bank_utr"] == "BANKUTR12345"

    balance = owner.get("/api/v1/merchant/ledger/balance").json()
    assert balance == {"posted_paise": 490_000, "reserved_paise": 0, "available_paise": 490_000}
    replay = admin.post(
        f"/api/v1/admin/payouts/{payout['id']}/paid",
        json={"bank_utr": "BANKUTR12345"},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == payout["id"]
    saved = db.get(MerchantPayoutRequest, UUID(payout["id"]))
    assert saved is not None and saved.merchant_id == UUID(merchant["id"])
