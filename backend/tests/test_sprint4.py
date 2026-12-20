import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.kyc.models import KycCase
from tests.conftest import PASSWORD, merchant_payload


def register_active_merchant(make_client, staff, number: int = 1) -> dict[str, object]:  # type: ignore[no-untyped-def]
    maker = make_client(staff["maker"])
    response = maker.post("/api/v1/admin/merchants", json=merchant_payload(number))
    assert response.status_code == 201, response.text
    merchant: dict[str, object] = response.json()
    checker = make_client(staff["checker"])
    response = checker.post(f"/api/v1/admin/merchants/{merchant['id']}/status", json={"status": "ACTIVE"})
    assert response.status_code == 200, response.text
    return merchant


def upload_kyc_document(client: TestClient, case_id: str, document_type: str) -> None:
    response = client.post(
        f"/api/v1/merchant/kyc/{case_id}/evidence",
        data={"document_type": document_type},
        files={"file": (f"{document_type}.pdf", b"%PDF-1.4\nKYC test evidence", "application/pdf")},
    )
    assert response.status_code == 201, response.text


def test_kyc_and_maker_checker_funding_credit(make_client, staff, settings, tmp_path, db: Session) -> None:  # type: ignore[no-untyped-def]
    settings(evidence_storage_dir=str(tmp_path / "evidence"))
    merchant = register_active_merchant(make_client, staff)
    owner = make_client("owner1@m.example.com", password=PASSWORD)

    draft_response = owner.post(
        "/api/v1/merchant/kyc",
        json={"pan": "ABCDE1234F", "gstin": None},
    )
    assert draft_response.status_code == 200, draft_response.text
    draft = draft_response.json()
    assert draft["status"] == "DRAFT" and draft["pan_last4"] == "234F"
    assert "pan" not in draft and "pan_encrypted" not in draft
    missing_docs = owner.post(f"/api/v1/merchant/kyc/{draft['id']}/submit", json={"consent": True})
    assert missing_docs.status_code == 409

    upload_kyc_document(owner, draft["id"], "PAN_CARD")
    upload_kyc_document(owner, draft["id"], "BUSINESS_PROOF")
    missing_consent = owner.post(f"/api/v1/merchant/kyc/{draft['id']}/submit", json={"consent": False})
    assert missing_consent.status_code == 422
    submitted = owner.post(f"/api/v1/merchant/kyc/{draft['id']}/submit", json={"consent": True})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "PENDING"
    assert submitted.json()["consent_version"] == "kyc-consent-v1"

    checker = make_client(staff["checker"])
    merchant_case = checker.get(f"/api/v1/admin/merchants/{merchant['id']}/kyc")
    assert merchant_case.status_code == 200, merchant_case.text
    assert merchant_case.json()["id"] == draft["id"]
    assert merchant_case.json()["status"] == "PENDING"
    comment = "Please provide a clearer business proof."
    shared = checker.post(
        f"/api/v1/admin/kyc/cases/{draft['id']}/comment",
        json={"comment": comment},
    )
    assert shared.status_code == 200, shared.text
    assert shared.json()["review_reason"] == comment
    assert owner.get("/api/v1/merchant/kyc").json()["review_reason"] == comment

    stored_case = db.scalar(select(KycCase).where(KycCase.id == uuid.UUID(draft["id"])))
    assert stored_case is not None and "ABCDE1234F" not in stored_case.pan_encrypted

    request_response = owner.post(
        "/api/v1/merchant/funding-requests",
        json={"amount_rupees": "100.50", "utr": "bankref123456"},
    )
    assert request_response.status_code == 201, request_response.text
    funding = request_response.json()
    assert funding["amount_paise"] == 10_050 and funding["utr"] == "BANKREF123456"
    evidence = owner.post(
        f"/api/v1/merchant/funding-requests/{funding['id']}/evidence",
        files={"file": ("receipt.pdf", b"%PDF-1.4\nPayment receipt", "application/pdf")},
    )
    assert evidence.status_code == 201, evidence.text

    maker = make_client(staff["admin"])
    csv_content = b"transaction_date,amount,utr,description\n2026-12-20,100.50,BANKREF123456,Merchant transfer\n"
    imported = maker.post(
        "/api/v1/admin/funding/statement-imports",
        files={"file": ("statement.csv", csv_content, "text/csv")},
    )
    assert imported.status_code == 201, imported.text
    lines = maker.get("/api/v1/admin/funding/statement-lines", params={"status": "UNMATCHED"}).json()
    assert lines["total"] == 1
    matched = maker.post(
        "/api/v1/admin/funding/matches",
        json={"funding_request_id": funding["id"], "statement_line_id": lines["items"][0]["id"]},
    )
    assert matched.status_code == 200 and matched.json()["status"] == "MATCHED"
    assert maker.post(f"/api/v1/admin/funding/requests/{funding['id']}/approve").status_code == 403
    ops_maker = make_client(staff["maker"])
    assert ops_maker.post(f"/api/v1/admin/funding/requests/{funding['id']}/approve").status_code == 403
    assert checker.post(f"/api/v1/admin/funding/requests/{funding['id']}/approve").status_code == 409

    reviewed = checker.post(
        f"/api/v1/admin/kyc/cases/{draft['id']}/review",
        json={"decision": "APPROVED"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["review_reason"] == comment
    evidence_id = reviewed.json()["evidence"][0]["id"]
    downloaded = checker.get(f"/api/v1/admin/kyc/evidence/{evidence_id}")
    assert downloaded.status_code == 200 and downloaded.content.startswith(b"%PDF-")
    assert downloaded.headers["content-disposition"].startswith("attachment;")

    approved = checker.post(f"/api/v1/admin/funding/requests/{funding['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["ledger_transaction_id"]
    assert checker.post(f"/api/v1/admin/funding/requests/{funding['id']}/approve").status_code == 409
    balance = owner.get("/api/v1/merchant/ledger/balance")
    assert balance.status_code == 200 and balance.json()["posted_paise"] == 10_050


def test_admin_can_enter_upload_and_submit_merchant_kyc(make_client, staff, settings, tmp_path) -> None:  # type: ignore[no-untyped-def]
    settings(evidence_storage_dir=str(tmp_path / "evidence"))
    merchant = register_active_merchant(make_client, staff, number=12)
    maker = make_client(staff["maker"])
    checker = make_client(staff["checker"])

    draft = maker.post(
        f"/api/v1/admin/merchants/{merchant['id']}/kyc",
        json={"pan": "ABCDE1234F", "gstin": None},
    )
    assert draft.status_code == 200, draft.text
    case = draft.json()

    for document_type in ("PAN_CARD", "BUSINESS_PROOF"):
        uploaded = maker.post(
            f"/api/v1/admin/merchants/{merchant['id']}/kyc/{case['id']}/evidence",
            data={"document_type": document_type},
            files={"file": (f"{document_type}.pdf", b"%PDF-1.4\nAdmin KYC evidence", "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text

    submitted = maker.post(
        f"/api/v1/admin/merchants/{merchant['id']}/kyc/{case['id']}/submit",
        json={"consent": True},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "PENDING"
    assert submitted.json()["evidence"] and submitted.json()["consent_version"] == "kyc-consent-v1"

    duplicate = maker.post(
        f"/api/v1/admin/merchants/{merchant['id']}/kyc",
        json={"pan": "ABCDE1234F", "gstin": None},
    )
    assert duplicate.status_code == 409
    assert (
        checker.post(
            f"/api/v1/admin/merchants/{merchant['id']}/kyc",
            json={"pan": "ABCDE1234F", "gstin": None},
        ).status_code
        == 403
    )

    approved = maker.post(
        f"/api/v1/admin/kyc/cases/{case['id']}/review",
        json={"decision": "APPROVED"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"


def test_bank_statement_import_rejects_invalid_rows(make_client, staff) -> None:  # type: ignore[no-untyped-def]
    maker = make_client(staff["maker"])
    bad_precision = b"transaction_date,amount,utr,description\n2026-12-20,10.001,BANKREF123456,too precise\n"
    response = maker.post(
        "/api/v1/admin/funding/statement-imports",
        files={"file": ("statement.csv", bad_precision, "text/csv")},
    )
    assert response.status_code == 409
    duplicate = (
        b"transaction_date,amount,utr,description\n"
        b"2026-12-20,10.00,BANKREF123456,first\n"
        b"2026-12-20,10.00,BANKREF123456,duplicate\n"
    )
    response = maker.post(
        "/api/v1/admin/funding/statement-imports",
        files={"file": ("statement.csv", duplicate, "text/csv")},
    )
    assert response.status_code == 409


def test_funding_match_requires_exact_utr_and_amount(make_client, staff) -> None:  # type: ignore[no-untyped-def]
    register_active_merchant(make_client, staff)
    owner = make_client("owner1@m.example.com", password=PASSWORD)
    request = owner.post(
        "/api/v1/merchant/funding-requests",
        json={"amount_rupees": "100.50", "utr": "BANKREF123456"},
    ).json()
    maker = make_client(staff["maker"])
    imported = maker.post(
        "/api/v1/admin/funding/statement-imports",
        files={
            "file": (
                "statement.csv",
                b"transaction_date,amount,utr,description\n2026-12-20,100.51,BANKREF123456,Wrong amount\n",
                "text/csv",
            )
        },
    )
    assert imported.status_code == 201, imported.text
    line = maker.get("/api/v1/admin/funding/statement-lines", params={"status": "UNMATCHED"}).json()["items"][0]
    response = maker.post(
        "/api/v1/admin/funding/matches",
        json={"funding_request_id": request["id"], "statement_line_id": line["id"]},
    )
    assert response.status_code == 409
    assert owner.get("/api/v1/merchant/funding-requests").json()["items"][0]["status"] == "PENDING"
