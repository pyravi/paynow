import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict, NotFound
from app.integrations.bbps.provider import MockBbpsProvider
from app.modules.audit import service as audit
from app.modules.bbps.models import BbpsPayment
from app.modules.bbps.service import list_billers
from app.modules.commissions.models import BillerCommissionRate
from app.modules.commissions.schemas import (
    CommissionRateIn,
    CommissionRateOut,
    CommissionRecordOut,
)
from app.modules.identity.models import User


def list_rates(db: Session) -> list[CommissionRateOut]:
    billers = list_billers(None, provider=MockBbpsProvider())
    rates = {row.biller_code: row for row in db.scalars(select(BillerCommissionRate)).all()}
    return [
        CommissionRateOut(
            biller_code=biller.code,
            biller_name=biller.name,
            rate_bps=rates[biller.code].rate_bps if biller.code in rates else 0,
            updated_by=rates[biller.code].updated_by if biller.code in rates else None,
            updated_at=rates[biller.code].updated_at if biller.code in rates else None,
        )
        for biller in billers
    ]


def update_rate(
    db: Session,
    *,
    actor: User,
    biller_code: str,
    data: CommissionRateIn,
    ctx: RequestContext,
) -> CommissionRateOut:
    biller = next((item for item in list_billers(None, provider=MockBbpsProvider()) if item.code == biller_code), None)
    if biller is None:
        raise NotFound("Biller not found")
    rate = db.scalar(
        select(BillerCommissionRate).where(BillerCommissionRate.biller_code == biller_code).with_for_update()
    )
    before = {"rate_bps": rate.rate_bps if rate is not None else 0}
    if rate is None:
        rate = BillerCommissionRate(biller_code=biller_code, rate_bps=data.rate_bps, updated_by=actor.id)
        db.add(rate)
    else:
        rate.rate_bps = data.rate_bps
        rate.updated_by = actor.id
    try:
        db.flush()
        audit.record(
            db,
            action="commission.rate_updated",
            entity_type="biller_commission_rate",
            entity_id=rate.id,
            actor_user_id=actor.id,
            before=before,
            after={"biller_code": biller_code, "rate_bps": data.rate_bps},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Commission rate changed concurrently; reload and try again") from exc
    return CommissionRateOut(
        biller_code=biller_code,
        biller_name=biller.name,
        rate_bps=rate.rate_bps,
        updated_by=rate.updated_by,
        updated_at=rate.updated_at,
    )


def list_records(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[CommissionRecordOut], int]:
    stmt = select(BbpsPayment).where(
        BbpsPayment.commission_paise > 0,
        BbpsPayment.status.in_(("SUCCEEDED", "REFUND_PENDING")),
    )
    if merchant_id is not None:
        stmt = stmt.where(BbpsPayment.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    payments = db.scalars(
        stmt.order_by(BbpsPayment.created_at.desc(), BbpsPayment.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [
        CommissionRecordOut(
            payment_id=payment.id,
            biller_code=payment.biller_code,
            biller_name=payment.biller_name,
            amount_paise=payment.amount_paise,
            commission_bps=payment.commission_bps,
            commission_paise=payment.commission_paise,
            created_at=payment.created_at,
        )
        for payment in payments
    ], total
