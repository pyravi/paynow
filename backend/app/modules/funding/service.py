import csv
import hashlib
import io
import logging
import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.funding.models import BankStatementImport, BankStatementLine, FundingRequest
from app.modules.funding.schemas import FundingRequestIn, FundingRequestOut, StatementLineOut
from app.modules.identity.models import User
from app.modules.kyc import storage
from app.modules.kyc.models import KycCase
from app.modules.ledger import service as ledger
from app.modules.merchants.models import Merchant

MAX_STATEMENT_BYTES = 5 * 1024 * 1024
MAX_STATEMENT_LINES = 10_000
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
MAX_AMOUNT_PAISE = 10**13
UTR_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9/-]{5,34}$")
STATEMENT_HEADERS = ("transaction_date", "amount", "utr", "description")
ALLOWED_EVIDENCE_CONTENT = {
    "application/pdf": (b"%PDF-", ".pdf"),
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
}
logger = logging.getLogger(__name__)


def _merchant(db: Session, merchant_id: uuid.UUID) -> Merchant:
    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise NotFound("Merchant not found")
    return merchant


def _request_out(db: Session, request: FundingRequest) -> FundingRequestOut:
    merchant = _merchant(db, request.merchant_id)
    return FundingRequestOut(
        id=request.id,
        merchant_id=merchant.id,
        merchant_code=merchant.code,
        merchant_name=merchant.legal_name,
        amount_paise=request.amount_paise,
        utr=request.utr,
        status=request.status,
        matched_at=request.matched_at,
        reviewed_at=request.reviewed_at,
        review_reason=request.review_reason,
        ledger_transaction_id=request.ledger_transaction_id,
        evidence_filename=request.evidence_filename,
        evidence_content_type=request.evidence_content_type,
        evidence_size_bytes=request.evidence_size_bytes,
        evidence_uploaded_at=request.evidence_uploaded_at,
        created_at=request.created_at,
    )


def _parse_statement(content: bytes) -> list[tuple[date, int, str, str]]:
    if not content or len(content) > MAX_STATEMENT_BYTES:
        raise Conflict("Bank statement CSV must be between 1 byte and 5 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Conflict("Bank statement CSV must use UTF-8 encoding") from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None or tuple(reader.fieldnames) != STATEMENT_HEADERS:
        raise Conflict("CSV headers must be transaction_date,amount,utr,description in that order")

    lines: list[tuple[date, int, str, str]] = []
    seen_utrs: set[str] = set()
    try:
        for line_number, row in enumerate(reader, start=2):
            if line_number > MAX_STATEMENT_LINES + 1:
                raise Conflict("A statement import cannot exceed 10,000 rows")
            if None in row or any(value is None for value in row.values()):
                raise Conflict(f"CSV row {line_number} has missing or extra columns")
            date_value = date.fromisoformat(row["transaction_date"].strip())
            amount = Decimal(row["amount"].strip())
            exponent = amount.as_tuple().exponent
            if (
                not amount.is_finite()
                or amount <= 0
                or amount > Decimal(MAX_AMOUNT_PAISE) / 100
                or not isinstance(exponent, int)
                or exponent < -2
            ):
                raise Conflict(f"CSV row {line_number} has an invalid amount")
            paise = int(amount * 100)
            if paise > MAX_AMOUNT_PAISE:
                raise Conflict(f"CSV row {line_number} amount exceeds the allowed limit")
            utr = row["utr"].strip().upper()
            if not UTR_PATTERN.fullmatch(utr):
                raise Conflict(f"CSV row {line_number} has an invalid UTR")
            if utr in seen_utrs:
                raise Conflict(f"CSV contains duplicate UTR {utr}")
            seen_utrs.add(utr)
            description = row["description"].strip()
            if len(description) > 255:
                raise Conflict(f"CSV row {line_number} description exceeds 255 characters")
            lines.append((date_value, paise, utr, description))
    except (ValueError, InvalidOperation) as exc:
        raise Conflict("Bank statement CSV contains an invalid date or amount") from exc
    if not lines:
        raise Conflict("Bank statement CSV has no transaction rows")
    return lines


def create_request(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    data: FundingRequestIn,
    ctx: RequestContext,
) -> FundingRequestOut:
    merchant = _merchant(db, merchant_id)
    if merchant.status != "ACTIVE":
        raise Forbidden("Only active merchants can request funding")
    amount_paise = int(data.amount_rupees * 100)
    if amount_paise <= 0 or amount_paise > MAX_AMOUNT_PAISE:
        raise Conflict("Funding amount is outside the allowed limit")
    request = FundingRequest(
        merchant_id=merchant_id,
        requested_by=actor.id,
        amount_paise=amount_paise,
        utr=data.utr,
        status="PENDING",
    )
    try:
        db.add(request)
        db.flush()
        audit.record(
            db,
            action="funding.requested",
            entity_type="funding_request",
            entity_id=request.id,
            actor_user_id=actor.id,
            merchant_id=merchant_id,
            after={"amount_paise": amount_paise, "utr": request.utr, "status": request.status},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("A funding request already uses this UTR") from exc
    return _request_out(db, request)


def upload_evidence(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    request_id: uuid.UUID,
    filename: str,
    content_type: str,
    content: bytes,
    ctx: RequestContext,
) -> FundingRequestOut:
    request = db.scalar(
        select(FundingRequest)
        .where(FundingRequest.id == request_id, FundingRequest.merchant_id == merchant_id)
        .with_for_update()
    )
    if request is None:
        raise NotFound("Funding request not found")
    if request.status != "PENDING":
        raise Conflict("Payment evidence can only be uploaded to a pending funding request")
    if request.evidence_storage_key:
        raise Conflict("Payment evidence is already uploaded for this request")
    if not content or len(content) > MAX_EVIDENCE_BYTES:
        raise Conflict("Payment evidence must be between 1 byte and 10 MB")
    signature = ALLOWED_EVIDENCE_CONTENT.get(content_type)
    if signature is None or not content.startswith(signature[0]):
        raise Conflict("Payment evidence must be a valid PDF, JPEG, or PNG")

    evidence_id = uuid.uuid4()
    storage_key = f"funding/{merchant_id}/{request.id}/{evidence_id}{signature[1]}"
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:255] or f"payment-proof{signature[1]}"
    sha256 = hashlib.sha256(content).hexdigest()
    storage.put_object(storage_key, content, content_type)
    try:
        request.evidence_storage_key = storage_key
        request.evidence_filename = safe_filename
        request.evidence_content_type = content_type
        request.evidence_size_bytes = len(content)
        request.evidence_sha256 = sha256
        request.evidence_uploaded_at = utcnow()
        db.flush()
        audit.record(
            db,
            action="funding.evidence_uploaded",
            entity_type="funding_request",
            entity_id=request.id,
            actor_user_id=actor.id,
            merchant_id=merchant_id,
            after={"filename": safe_filename, "size_bytes": len(content), "sha256": sha256},
            ctx=ctx,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        try:
            storage.delete_object(storage_key)
        except (OSError, BotoCoreError, ClientError):
            logger.exception(
                "Could not remove funding evidence after database failure",
                extra={"funding_request_id": str(request.id)},
            )
        raise
    return _request_out(db, request)


def get_evidence(db: Session, *, actor: User, request_id: uuid.UUID, ctx: RequestContext) -> tuple[str, str, bytes]:
    request = db.get(FundingRequest, request_id)
    if request is None or not request.evidence_storage_key:
        raise NotFound("Payment evidence not found")
    if not request.evidence_filename or not request.evidence_content_type:
        raise Conflict("Payment evidence metadata is incomplete")
    content = storage.get_object(request.evidence_storage_key)
    audit.record(
        db,
        action="funding.evidence_downloaded",
        entity_type="funding_request",
        entity_id=request.id,
        actor_user_id=actor.id,
        merchant_id=request.merchant_id,
        meta={"filename": request.evidence_filename},
        ctx=ctx,
    )
    db.commit()
    return request.evidence_filename, request.evidence_content_type, content


def list_requests(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[FundingRequestOut], int]:
    stmt = select(FundingRequest)
    if merchant_id is not None:
        stmt = stmt.where(FundingRequest.merchant_id == merchant_id)
    if status:
        stmt = stmt.where(FundingRequest.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(FundingRequest.created_at.desc(), FundingRequest.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_request_out(db, request) for request in rows], total


def import_statement(
    db: Session,
    *,
    actor: User,
    filename: str,
    content: bytes,
    ctx: RequestContext,
) -> BankStatementImport:
    parsed = _parse_statement(content)
    import_id = uuid.uuid4()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:255] or f"statement-{import_id}.csv"
    statement = BankStatementImport(
        id=import_id,
        filename=safe_name,
        sha256=hashlib.sha256(content).hexdigest(),
        line_count=len(parsed),
        uploaded_by=actor.id,
    )
    try:
        db.add(statement)
        db.flush()
        for line_number, (transaction_date, amount_paise, utr, description) in enumerate(parsed, start=1):
            db.add(
                BankStatementLine(
                    import_id=statement.id,
                    line_number=line_number,
                    transaction_date=transaction_date,
                    amount_paise=amount_paise,
                    utr=utr,
                    description=description,
                    status="UNMATCHED",
                )
            )
        db.flush()
        audit.record(
            db,
            action="funding.statement_imported",
            entity_type="bank_statement_import",
            entity_id=statement.id,
            actor_user_id=actor.id,
            after={"line_count": statement.line_count, "sha256": statement.sha256},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("The statement contains a UTR that was imported previously") from exc
    return statement


def list_statement_lines(
    db: Session, *, status: str | None, page: int, page_size: int
) -> tuple[list[StatementLineOut], int]:
    stmt = select(BankStatementLine)
    if status:
        stmt = stmt.where(BankStatementLine.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(BankStatementLine.transaction_date.desc(), BankStatementLine.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [StatementLineOut.model_validate(row, from_attributes=True) for row in rows], total


def match_statement_line(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    statement_line_id: uuid.UUID,
    ctx: RequestContext,
) -> FundingRequestOut:
    request = db.scalar(select(FundingRequest).where(FundingRequest.id == request_id).with_for_update())
    line = db.scalar(select(BankStatementLine).where(BankStatementLine.id == statement_line_id).with_for_update())
    if request is None or line is None:
        raise NotFound("Funding request or statement line not found")
    if request.status != "PENDING" or line.status != "UNMATCHED":
        raise Conflict("Only pending requests and unmatched statement lines can be matched")
    if not request.evidence_storage_key:
        raise Conflict("Payment evidence must be uploaded before the request can be matched")
    if request.utr != line.utr or request.amount_paise != line.amount_paise:
        raise Conflict("Funding request UTR and amount must exactly match the bank statement")

    request.status = "MATCHED"
    request.matched_by = actor.id
    request.matched_at = utcnow()
    line.status = "MATCHED"
    line.funding_request_id = request.id
    db.flush()
    audit.record(
        db,
        action="funding.matched",
        entity_type="funding_request",
        entity_id=request.id,
        actor_user_id=actor.id,
        merchant_id=request.merchant_id,
        before={"status": "PENDING"},
        after={"status": "MATCHED", "statement_line_id": str(line.id)},
        ctx=ctx,
    )
    db.commit()
    return _request_out(db, request)


def _require_other_maker(db: Session, request: FundingRequest, actor: User, line: BankStatementLine | None) -> None:
    if request.matched_by == actor.id:
        raise Forbidden("The operator who matched a request cannot review it")
    if line is not None:
        statement = db.get(BankStatementImport, line.import_id)
        if statement is not None and statement.uploaded_by == actor.id:
            raise Forbidden("The operator who imported the statement cannot review its funding request")


def approve_request(db: Session, *, actor: User, request_id: uuid.UUID, ctx: RequestContext) -> FundingRequestOut:
    request = db.scalar(select(FundingRequest).where(FundingRequest.id == request_id).with_for_update())
    if request is None:
        raise NotFound("Funding request not found")
    if request.status != "MATCHED":
        raise Conflict("Only a matched funding request can be approved")
    if not request.evidence_storage_key:
        raise Conflict("Payment evidence must be uploaded before funding can be approved")
    line = db.scalar(select(BankStatementLine).where(BankStatementLine.funding_request_id == request.id))
    if line is None or line.status != "MATCHED":
        raise Conflict("The matched bank statement line is unavailable")
    _require_other_maker(db, request, actor, line)

    merchant = _merchant(db, request.merchant_id)
    if merchant.status != "ACTIVE":
        raise Conflict("Funding can only be credited to an active merchant")
    latest_kyc = db.scalar(
        select(KycCase).where(KycCase.merchant_id == merchant.id).order_by(KycCase.version.desc()).limit(1)
    )
    if latest_kyc is None or latest_kyc.status != "APPROVED":
        raise Conflict("Merchant KYC must be approved before funds can be credited")

    clearing = ledger.system_account(db, "SYS:FUNDING_CLEARING")
    wallet = ledger.ensure_merchant_account(db, merchant.id)
    txn = ledger.post_transaction(
        db,
        kind="FUNDING_CREDIT",
        idempotency_key=f"funding:{request.id}",
        reference_type="FUNDING_REQUEST",
        reference_id=str(request.id),
        description=f"Matched bank funding {request.utr}",
        actor_user_id=actor.id,
        lines=[ledger.debit(clearing.id, request.amount_paise), ledger.credit(wallet.id, request.amount_paise)],
    )
    request.status = "APPROVED"
    request.reviewed_by = actor.id
    request.reviewed_at = utcnow()
    request.ledger_transaction_id = txn.id
    line.status = "CREDITED"
    db.flush()
    audit.record(
        db,
        action="funding.approved",
        entity_type="funding_request",
        entity_id=request.id,
        actor_user_id=actor.id,
        merchant_id=request.merchant_id,
        before={"status": "MATCHED"},
        after={"status": "APPROVED", "ledger_transaction_id": str(txn.id)},
        ctx=ctx,
    )
    db.commit()
    return _request_out(db, request)


def reject_request(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    reason: str,
    ctx: RequestContext,
) -> FundingRequestOut:
    request = db.scalar(select(FundingRequest).where(FundingRequest.id == request_id).with_for_update())
    if request is None:
        raise NotFound("Funding request not found")
    if request.status not in {"PENDING", "MATCHED"}:
        raise Conflict("This funding request can no longer be rejected")
    line = db.scalar(select(BankStatementLine).where(BankStatementLine.funding_request_id == request.id))
    _require_other_maker(db, request, actor, line)
    before = {"status": request.status}
    request.status = "REJECTED"
    request.reviewed_by = actor.id
    request.reviewed_at = utcnow()
    request.review_reason = reason
    if line is not None:
        line.status = "REJECTED"
    db.flush()
    audit.record(
        db,
        action="funding.rejected",
        entity_type="funding_request",
        entity_id=request.id,
        actor_user_id=actor.id,
        merchant_id=request.merchant_id,
        before=before,
        after={"status": "REJECTED"},
        meta={"reason": reason},
        ctx=ctx,
    )
    db.commit()
    return _request_out(db, request)
