import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, IdempotencyConflict, NotFound
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity.models import User
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerBalance
from app.modules.settlements.models import ProviderSettlement
from app.modules.settlements.schemas import SettlementOut, SettlementRequestIn


def _out(item: ProviderSettlement) -> SettlementOut:
    return SettlementOut(
        id=item.id,
        amount_paise=item.amount_paise,
        status=item.status,
        bank_utr=item.bank_utr,
        ledger_transaction_id=item.ledger_transaction_id,
        requested_by=item.requested_by,
        reviewed_by=item.reviewed_by,
        review_reason=item.review_reason,
        created_at=item.created_at,
        reviewed_at=item.reviewed_at,
    )


def create_request(
    db: Session,
    *,
    actor: User,
    data: SettlementRequestIn,
    ctx: RequestContext,
) -> SettlementOut:
    existing = db.scalar(select(ProviderSettlement).where(ProviderSettlement.idempotency_key == data.idempotency_key))
    if existing is not None:
        if existing.requested_by != actor.id or existing.amount_paise != data.amount_paise:
            raise IdempotencyConflict("This idempotency key was already used for a different settlement")
        return _out(existing)
    payable = ledger.system_account(db, "SYS:PROVIDER_PAYABLE")
    balance = db.scalar(
        select(LedgerBalance)
        .where(LedgerBalance.account_id == payable.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if balance is None:
        raise Conflict("Provider payable balance is not initialized")
    existing = db.scalar(select(ProviderSettlement).where(ProviderSettlement.idempotency_key == data.idempotency_key))
    if existing is not None:
        if existing.requested_by != actor.id or existing.amount_paise != data.amount_paise:
            raise IdempotencyConflict("This idempotency key was already used for a different settlement")
        return _out(existing)
    pending_paise = (
        db.scalar(
            select(func.coalesce(func.sum(ProviderSettlement.amount_paise), 0)).where(
                ProviderSettlement.status == "PENDING"
            )
        )
        or 0
    )
    if balance.posted_paise - pending_paise < data.amount_paise:
        raise Conflict("Settlement exceeds the current provider payable")
    settlement = ProviderSettlement(
        amount_paise=data.amount_paise,
        requested_by=actor.id,
        idempotency_key=data.idempotency_key,
    )
    try:
        db.add(settlement)
        db.flush()
        audit.record(
            db,
            action="settlement.requested",
            entity_type="provider_settlement",
            entity_id=settlement.id,
            actor_user_id=actor.id,
            after={"amount_paise": settlement.amount_paise, "status": settlement.status},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(ProviderSettlement).where(ProviderSettlement.idempotency_key == data.idempotency_key)
        )
        if existing is not None and existing.requested_by == actor.id and existing.amount_paise == data.amount_paise:
            return _out(existing)
        raise Conflict("Settlement request could not be saved; retry with a new idempotency key") from exc
    return _out(settlement)


def list_requests(
    db: Session,
    *,
    page: int,
    page_size: int,
) -> tuple[list[SettlementOut], int]:
    stmt = select(ProviderSettlement)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ProviderSettlement.created_at.desc(), ProviderSettlement.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_out(item) for item in rows], total


def settle_request(
    db: Session,
    *,
    actor: User,
    settlement_id: uuid.UUID,
    bank_utr: str,
    ctx: RequestContext,
) -> SettlementOut:
    settlement = db.scalar(select(ProviderSettlement).where(ProviderSettlement.id == settlement_id).with_for_update())
    if settlement is None:
        raise NotFound("Settlement request not found")
    if settlement.status != "PENDING":
        raise Conflict("Only a pending settlement can be confirmed")
    if settlement.requested_by == actor.id:
        raise Forbidden("The requester cannot confirm their own settlement")
    txn = ledger.settle_provider_payable(
        db,
        amount_paise=settlement.amount_paise,
        idempotency_key=f"provider-settlement:{settlement.id}",
        reference_id=str(settlement.id),
        actor_user_id=actor.id,
    )
    settlement.status = "SETTLED"
    settlement.bank_utr = bank_utr.upper()
    settlement.reviewed_by = actor.id
    settlement.reviewed_at = utcnow()
    settlement.ledger_transaction_id = txn.id
    db.flush()
    audit.record(
        db,
        action="settlement.confirmed",
        entity_type="provider_settlement",
        entity_id=settlement.id,
        actor_user_id=actor.id,
        before={"status": "PENDING"},
        after={
            "status": "SETTLED",
            "amount_paise": settlement.amount_paise,
            "bank_utr": settlement.bank_utr,
            "ledger_transaction_id": str(txn.id),
        },
        meta={"confirmation": "Checker confirmed external payout was completed"},
        ctx=ctx,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("This bank reference has already been used") from exc
    return _out(settlement)


def reject_request(
    db: Session,
    *,
    actor: User,
    settlement_id: uuid.UUID,
    reason: str,
    ctx: RequestContext,
) -> SettlementOut:
    settlement = db.scalar(select(ProviderSettlement).where(ProviderSettlement.id == settlement_id).with_for_update())
    if settlement is None:
        raise NotFound("Settlement request not found")
    if settlement.status != "PENDING":
        raise Conflict("Only a pending settlement can be rejected")
    if settlement.requested_by == actor.id:
        raise Forbidden("The requester cannot reject their own settlement")
    settlement.status = "REJECTED"
    settlement.reviewed_by = actor.id
    settlement.reviewed_at = utcnow()
    settlement.review_reason = reason
    db.flush()
    audit.record(
        db,
        action="settlement.rejected",
        entity_type="provider_settlement",
        entity_id=settlement.id,
        actor_user_id=actor.id,
        before={"status": "PENDING"},
        after={"status": "REJECTED"},
        meta={"reason": reason},
        ctx=ctx,
    )
    db.commit()
    return _out(settlement)
