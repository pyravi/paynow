import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.time import utcnow
from app.integrations.bbps.provider import BbpsProvider, ProviderResult, ProviderTimeout, get_provider
from app.modules.audit import service as audit
from app.modules.bbps import service as bbps
from app.modules.bbps.models import BbpsPayment
from app.modules.disputes.models import Dispute, RefundRequest
from app.modules.disputes.schemas import (
    DisputeIn,
    DisputeOut,
    DisputeReviewIn,
    RefundOut,
    RefundRequestIn,
)
from app.modules.identity.models import User
from app.modules.ledger import service as ledger


def _refund_out(item: RefundRequest) -> RefundOut:
    return RefundOut(
        id=item.id,
        payment_id=item.payment_id,
        merchant_id=item.merchant_id,
        status=item.status,
        reason=item.reason,
        ledger_transaction_id=item.ledger_transaction_id,
        created_at=item.created_at,
        reviewed_at=item.reviewed_at,
    )


def _dispute_out(item: Dispute) -> DisputeOut:
    return DisputeOut(
        id=item.id,
        payment_id=item.payment_id,
        merchant_id=item.merchant_id,
        status=item.status,
        reason=item.reason,
        resolution_note=item.resolution_note,
        created_at=item.created_at,
        reviewed_at=item.reviewed_at,
    )


def request_refund(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    payment_id: uuid.UUID,
    data: RefundRequestIn,
    ctx: RequestContext,
) -> RefundOut:
    payment = db.scalar(
        select(BbpsPayment)
        .where(BbpsPayment.id == payment_id, BbpsPayment.merchant_id == merchant_id)
        .with_for_update()
    )
    if payment is None:
        raise NotFound("Payment not found")
    if payment.status != "SUCCEEDED" or payment.ledger_transaction_id is None:
        raise Conflict("Only a successful, unreversed payment can be refunded")
    refund = RefundRequest(
        payment_id=payment.id,
        merchant_id=merchant_id,
        requested_by=actor.id,
        reason=data.reason,
        status="PENDING",
    )
    bbps.mark_refund_pending(db, payment_id=payment.id)
    db.add(refund)
    db.flush()
    audit.record(
        db,
        action="refund.requested",
        entity_type="refund_request",
        entity_id=refund.id,
        actor_user_id=actor.id,
        merchant_id=merchant_id,
        after={"payment_id": str(payment.id), "status": "PENDING"},
        ctx=ctx,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("A refund request already exists for this payment") from exc
    return _refund_out(refund)


def list_refunds(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[RefundOut], int]:
    stmt = select(RefundRequest)
    if merchant_id is not None:
        stmt = stmt.where(RefundRequest.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(RefundRequest.created_at.desc(), RefundRequest.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [_refund_out(item) for item in rows], total


def _apply_refund_result(
    db: Session,
    *,
    refund_id: uuid.UUID,
    result: ProviderResult,
    actor: User,
    ctx: RequestContext,
) -> RefundOut:
    refund = db.scalar(select(RefundRequest).where(RefundRequest.id == refund_id).with_for_update())
    if refund is None:
        raise NotFound("Refund request not found")
    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == refund.payment_id).with_for_update())
    if payment is None:
        raise NotFound("Payment not found")
    if refund.status in {"APPROVED", "REJECTED", "FAILED"}:
        if (refund.status == "APPROVED") != (result.status == "SUCCESS"):
            raise Conflict("Provider returned a conflicting final refund status")
        return _refund_out(refund)
    if refund.status not in {"PROCESSING", "UNKNOWN"}:
        raise Conflict("Refund is not awaiting a provider result")

    before = refund.status
    if result.status == "SUCCESS":
        if payment.ledger_transaction_id is None:
            raise Conflict("Successful payment has no ledger transaction to reverse")
        reversal = ledger.reverse_transaction(
            db,
            transaction_id=payment.ledger_transaction_id,
            idempotency_key=f"refund:{refund.id}",
            reason=f"Approved refund {refund.id}",
            actor_user_id=actor.id,
        )
        refund.status = "APPROVED"
        refund.ledger_transaction_id = reversal.id
        bbps.finish_refund(db, payment_id=payment.id, successful=True)
    elif result.status == "FAILED":
        refund.status = "FAILED"
        bbps.finish_refund(db, payment_id=payment.id, successful=False)
    else:
        refund.status = "UNKNOWN"

    refund.reviewed_by = actor.id
    refund.reviewed_at = utcnow()
    db.flush()
    audit.record(
        db,
        action=f"refund.{refund.status.lower()}",
        entity_type="refund_request",
        entity_id=refund.id,
        actor_user_id=actor.id,
        merchant_id=refund.merchant_id,
        before={"status": before},
        after={"status": refund.status, "ledger_transaction_id": str(refund.ledger_transaction_id or "")},
        ctx=ctx,
    )
    db.commit()
    return _refund_out(refund)


def approve_refund(
    db: Session,
    *,
    actor: User,
    refund_id: uuid.UUID,
    ctx: RequestContext,
    provider: BbpsProvider | None = None,
) -> RefundOut:
    adapter = provider or get_provider(db)
    refund = db.scalar(select(RefundRequest).where(RefundRequest.id == refund_id).with_for_update())
    if refund is None:
        raise NotFound("Refund request not found")
    if refund.status != "PENDING":
        raise Conflict("Only a pending refund can be approved; inquire if its provider outcome is uncertain")
    if refund.requested_by == actor.id:
        raise Forbidden("The requester cannot approve their own refund")
    payment = db.get(BbpsPayment, refund.payment_id)
    if payment is None:
        raise NotFound("Payment not found")
    refund.status = "PROCESSING"
    refund.reviewed_by = actor.id
    refund.reviewed_at = utcnow()
    db.flush()
    audit.record(
        db,
        action="refund.processing",
        entity_type="refund_request",
        entity_id=refund.id,
        actor_user_id=actor.id,
        merchant_id=refund.merchant_id,
        before={"status": "PENDING"},
        after={"status": "PROCESSING"},
        ctx=ctx,
    )
    db.commit()

    try:
        result = adapter.refund(payment.id, payment.provider_reference)
    except ProviderTimeout:
        result = ProviderResult("UNKNOWN", None)
    return _apply_refund_result(db, refund_id=refund.id, result=result, actor=actor, ctx=ctx)


def inquire_refund(
    db: Session,
    *,
    actor: User,
    refund_id: uuid.UUID,
    ctx: RequestContext,
    provider: BbpsProvider | None = None,
) -> RefundOut:
    adapter = provider or get_provider(db)
    refund = db.scalar(select(RefundRequest).where(RefundRequest.id == refund_id).with_for_update())
    if refund is None:
        raise NotFound("Refund request not found")
    if refund.status not in {"PROCESSING", "UNKNOWN"}:
        raise Conflict("Only an uncertain refund can be inquired")
    payment = db.get(BbpsPayment, refund.payment_id)
    if payment is None:
        raise NotFound("Payment not found")
    try:
        result = adapter.inquire_refund(payment.id, payment.provider_reference)
    except ProviderTimeout:
        result = ProviderResult("UNKNOWN", None)
    return _apply_refund_result(db, refund_id=refund.id, result=result, actor=actor, ctx=ctx)


def reject_refund(
    db: Session,
    *,
    actor: User,
    refund_id: uuid.UUID,
    reason: str,
    ctx: RequestContext,
) -> RefundOut:
    refund = db.scalar(select(RefundRequest).where(RefundRequest.id == refund_id).with_for_update())
    if refund is None:
        raise NotFound("Refund request not found")
    if refund.status != "PENDING":
        raise Conflict("Only a pending refund can be rejected")
    if refund.requested_by == actor.id:
        raise Forbidden("The requester cannot reject their own refund")
    payment = db.get(BbpsPayment, refund.payment_id)
    if payment is None:
        raise NotFound("Payment not found")
    refund.status = "REJECTED"
    refund.reviewed_by = actor.id
    refund.reviewed_at = utcnow()
    bbps.finish_refund(db, payment_id=payment.id, successful=False)
    db.flush()
    audit.record(
        db,
        action="refund.rejected",
        entity_type="refund_request",
        entity_id=refund.id,
        actor_user_id=actor.id,
        merchant_id=refund.merchant_id,
        before={"status": "PENDING"},
        after={"status": "REJECTED"},
        meta={"reason": reason},
        ctx=ctx,
    )
    db.commit()
    return _refund_out(refund)


def open_dispute(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    data: DisputeIn,
    ctx: RequestContext,
) -> DisputeOut:
    payment = db.scalar(
        select(BbpsPayment)
        .where(BbpsPayment.id == data.payment_id, BbpsPayment.merchant_id == merchant_id)
        .with_for_update()
    )
    if payment is None:
        raise NotFound("Payment not found")
    if payment.status not in {"SUCCEEDED", "FAILED", "UNKNOWN", "REFUND_PENDING", "REFUNDED"}:
        raise Conflict("A dispute can only be opened after payment processing has started")
    dispute = Dispute(
        payment_id=payment.id,
        merchant_id=merchant_id,
        opened_by=actor.id,
        reason=data.reason,
    )
    db.add(dispute)
    db.flush()
    audit.record(
        db,
        action="dispute.opened",
        entity_type="bbps_dispute",
        entity_id=dispute.id,
        actor_user_id=actor.id,
        merchant_id=merchant_id,
        after={"payment_id": str(payment.id), "status": dispute.status},
        ctx=ctx,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("A dispute already exists for this payment") from exc
    return _dispute_out(dispute)


def list_disputes(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[DisputeOut], int]:
    stmt = select(Dispute)
    if merchant_id is not None:
        stmt = stmt.where(Dispute.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Dispute.created_at.desc(), Dispute.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [_dispute_out(item) for item in rows], total


def review_dispute(
    db: Session,
    *,
    actor: User,
    dispute_id: uuid.UUID,
    data: DisputeReviewIn,
    ctx: RequestContext,
) -> DisputeOut:
    dispute = db.scalar(select(Dispute).where(Dispute.id == dispute_id).with_for_update())
    if dispute is None:
        raise NotFound("Dispute not found")
    if dispute.status != "OPEN":
        raise Conflict("Only an open dispute can be reviewed")
    if dispute.opened_by == actor.id:
        raise Forbidden("The operator who opened a dispute cannot review it")
    dispute.status = data.decision
    dispute.reviewed_by = actor.id
    dispute.reviewed_at = utcnow()
    dispute.resolution_note = data.note
    db.flush()
    audit.record(
        db,
        action=f"dispute.{data.decision.lower()}",
        entity_type="bbps_dispute",
        entity_id=dispute.id,
        actor_user_id=actor.id,
        merchant_id=dispute.merchant_id,
        before={"status": "OPEN"},
        after={"status": data.decision, "ledger_changed": False},
        meta={"note": data.note},
        ctx=ctx,
    )
    db.commit()
    return _dispute_out(dispute)
