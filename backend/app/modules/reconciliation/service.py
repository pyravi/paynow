import csv
import hashlib
import io
import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict
from app.modules.audit import service as audit
from app.modules.bbps.models import BbpsPayment
from app.modules.identity.models import User
from app.modules.reconciliation.models import ReconciliationLine, ReconciliationRun
from app.modules.reconciliation.schemas import ReconciliationLineOut, ReconciliationRunOut

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_LINES = 10_000
MAX_AMOUNT_PAISE = 10**13
HEADERS = ("provider_reference", "status", "amount", "transaction_date")
REFERENCE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/-]{5,99}$")
VALID_STATUSES = {"SUCCESS", "FAILED", "UNKNOWN"}


def _parse(content: bytes) -> list[tuple[str, str, int, date]]:
    if not content or len(content) > MAX_FILE_BYTES:
        raise Conflict("Provider statement must be between 1 byte and 5 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Conflict("Provider statement CSV must use UTF-8 encoding") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None or tuple(reader.fieldnames) != HEADERS:
        raise Conflict("CSV headers must be provider_reference,status,amount,transaction_date in that order")
    lines: list[tuple[str, str, int, date]] = []
    seen: set[str] = set()
    try:
        for line_number, row in enumerate(reader, start=2):
            if line_number > MAX_LINES + 1:
                raise Conflict("A reconciliation import cannot exceed 10,000 rows")
            if None in row or any(value is None for value in row.values()):
                raise Conflict(f"CSV row {line_number} has missing or extra columns")
            reference = row["provider_reference"].strip().upper()
            status = row["status"].strip().upper()
            amount = Decimal(row["amount"].strip())
            exponent = amount.as_tuple().exponent
            if not REFERENCE_PATTERN.fullmatch(reference):
                raise Conflict(f"CSV row {line_number} has an invalid provider reference")
            if reference in seen:
                raise Conflict(f"CSV contains duplicate provider reference {reference}")
            if status not in VALID_STATUSES:
                raise Conflict(f"CSV row {line_number} has an invalid status")
            if (
                not amount.is_finite()
                or amount <= 0
                or amount > Decimal(MAX_AMOUNT_PAISE) / 100
                or not isinstance(exponent, int)
                or exponent < -2
            ):
                raise Conflict(f"CSV row {line_number} has an invalid amount")
            amount_paise = int(amount * 100)
            transaction_date = date.fromisoformat(row["transaction_date"].strip())
            lines.append((reference, status, amount_paise, transaction_date))
            seen.add(reference)
    except (ValueError, InvalidOperation) as exc:
        raise Conflict("Provider statement contains an invalid date or amount") from exc
    if not lines:
        raise Conflict("Provider statement CSV has no transaction rows")
    return lines


def import_statement(
    db: Session,
    *,
    actor: User,
    filename: str,
    content: bytes,
    ctx: RequestContext,
) -> ReconciliationRunOut:
    parsed = _parse(content)
    run_id = uuid.uuid4()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:255] or f"provider-{run_id}.csv"
    run = ReconciliationRun(
        id=run_id,
        filename=safe_name,
        sha256=hashlib.sha256(content).hexdigest(),
        line_count=0,
        exception_count=0,
        uploaded_by=actor.id,
    )
    db.add(run)
    db.flush()
    seen_references = {row[0] for row in parsed}
    exception_count = 0
    line_count = 0

    for reference, provider_status, amount_paise, transaction_date in parsed:
        payment = db.scalar(select(BbpsPayment).where(BbpsPayment.provider_reference == reference))
        result = "MATCHED"
        detail = "Provider row matches local payment"
        if payment is None:
            result, detail = "UNKNOWN_REFERENCE", "Provider reference is not present locally"
        elif payment.amount_paise != amount_paise:
            result, detail = "AMOUNT_MISMATCH", "Provider amount differs from the local payment"
        else:
            local_status = {
                "SUCCEEDED": "SUCCESS",
                "REFUND_PENDING": "SUCCESS",
                "REFUNDED": "SUCCESS",
                "FAILED": "FAILED",
                "UNKNOWN": "UNKNOWN",
            }.get(payment.status)
            if provider_status != local_status:
                result, detail = "STATUS_MISMATCH", "Provider status differs from the local payment"
        db.add(
            ReconciliationLine(
                run_id=run.id,
                payment_id=payment.id if payment is not None else None,
                provider_reference=reference,
                provider_status=provider_status,
                transaction_date=transaction_date,
                amount_paise=amount_paise,
                result=result,
                detail=detail,
            )
        )
        line_count += 1
        exception_count += result != "MATCHED"

    start_date = min(row[3] for row in parsed)
    end_date = max(row[3] for row in parsed)
    local_payments = db.scalars(
        select(BbpsPayment).where(
            BbpsPayment.provider_reference.is_not(None),
            func.date(BbpsPayment.created_at) >= start_date,
            func.date(BbpsPayment.created_at) <= end_date,
        )
    ).all()
    for payment in local_payments:
        local_reference = payment.provider_reference
        if local_reference is None or local_reference in seen_references:
            continue
        if line_count >= MAX_LINES:
            raise Conflict("A reconciliation run cannot exceed 10,000 matched and exception rows")
        db.add(
            ReconciliationLine(
                run_id=run.id,
                payment_id=payment.id,
                provider_reference=local_reference,
                provider_status="MISSING",
                transaction_date=payment.created_at.date(),
                amount_paise=payment.amount_paise,
                result="LOCAL_MISSING",
                detail="Local payment is absent from the provider statement",
            )
        )
        line_count += 1
        exception_count += 1

    run.line_count = line_count
    run.exception_count = exception_count
    db.flush()
    audit.record(
        db,
        action="reconciliation.imported",
        entity_type="reconciliation_run",
        entity_id=run.id,
        actor_user_id=actor.id,
        after={"line_count": line_count, "exception_count": exception_count, "sha256": run.sha256},
        ctx=ctx,
    )
    db.commit()
    return ReconciliationRunOut.model_validate(run, from_attributes=True)


def list_runs(db: Session, *, page: int, page_size: int) -> tuple[list[ReconciliationRunOut], int]:
    stmt = select(ReconciliationRun)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ReconciliationRun.created_at.desc(), ReconciliationRun.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [ReconciliationRunOut.model_validate(row, from_attributes=True) for row in rows], total


def list_lines(
    db: Session,
    *,
    run_id: uuid.UUID,
    page: int,
    page_size: int,
) -> tuple[list[ReconciliationLineOut], int]:
    stmt = select(ReconciliationLine).where(ReconciliationLine.run_id == run_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ReconciliationLine.result, ReconciliationLine.provider_reference)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [ReconciliationLineOut.model_validate(row, from_attributes=True) for row in rows], total
