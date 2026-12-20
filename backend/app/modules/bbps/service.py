import hashlib
import hmac
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, IdempotencyConflict, NotFound
from app.core.time import utcnow
from app.integrations.bbps.provider import BbpsProvider, MockBbpsProvider, ProviderResult, ProviderTimeout, get_provider
from app.modules.audit import service as audit
from app.modules.bbps.models import (
    BbpsPayment,
    BbpsWebhookEvent,
    BillerAvailability,
    BillFetch,
    ProviderRuntimeConfig,
)
from app.modules.bbps.schemas import (
    BillerAdminOut,
    BillerAvailabilityIn,
    BillerOut,
    BillFetchIn,
    BillFetchOut,
    PaymentOut,
    ProviderConfigIn,
    ProviderConfigOut,
    WebhookIn,
)
from app.modules.commissions.models import BillerCommissionRate
from app.modules.identity.models import User
from app.modules.kyc.models import KycCase
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerHold
from app.modules.merchants.models import Merchant

BILL_FETCH_TTL = timedelta(minutes=15)
FINAL_PAYMENT_STATUSES = {"SUCCEEDED", "FAILED", "REFUNDED"}


def _reference_hash(customer_reference: str) -> str:
    return hmac.new(
        get_settings().app_secret_key.encode(),
        customer_reference.strip().encode(),
        hashlib.sha256,
    ).hexdigest()


def _require_merchant(db: Session, merchant_id: uuid.UUID) -> Merchant:
    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise NotFound("Merchant not found")
    if merchant.status != "ACTIVE":
        raise Forbidden("Only active merchants can use BBPS")
    latest_kyc = db.scalar(
        select(KycCase).where(KycCase.merchant_id == merchant_id).order_by(KycCase.version.desc()).limit(1)
    )
    if latest_kyc is None or latest_kyc.status != "APPROVED":
        raise Conflict("Merchant KYC must be approved before using BBPS")
    return merchant


def list_categories(db: Session, provider: BbpsProvider | None = None) -> list[str]:
    billers = (provider or get_provider(db)).billers()
    disabled_codes = set(
        db.scalars(select(BillerAvailability.biller_code).where(BillerAvailability.enabled.is_(False))).all()
    )
    return sorted({biller.category for biller in billers if biller.code not in disabled_codes})


def list_billers(
    category: str | None, provider: BbpsProvider | None = None, db: Session | None = None
) -> list[BillerOut]:
    billers = (provider or get_provider(db)).billers(category)
    if db is not None:
        disabled_codes = set(
            db.scalars(select(BillerAvailability.biller_code).where(BillerAvailability.enabled.is_(False))).all()
        )
        billers = [biller for biller in billers if biller.code not in disabled_codes]
    return [
        BillerOut(
            code=biller.code,
            name=biller.name,
            category=biller.category,
            customer_reference_label=biller.customer_reference_label,
        )
        for biller in billers
    ]


def list_admin_billers(db: Session, category: str | None = None) -> list[BillerAdminOut]:
    if get_settings().is_production:
        return []
    availability = {row.biller_code: row.enabled for row in db.scalars(select(BillerAvailability)).all()}
    return [
        BillerAdminOut(
            code=biller.code,
            name=biller.name,
            category=biller.category,
            customer_reference_label=biller.customer_reference_label,
            enabled=availability.get(biller.code, True),
        )
        for biller in MockBbpsProvider().billers(category)
    ]


def set_biller_availability(
    db: Session,
    *,
    actor: User,
    biller_code: str,
    data: BillerAvailabilityIn,
    ctx: RequestContext,
) -> BillerAdminOut:
    if get_settings().is_production:
        raise Conflict("Biller availability cannot be managed until a production provider is integrated")
    biller = next((item for item in MockBbpsProvider().billers() if item.code == biller_code), None)
    if biller is None:
        raise NotFound("Biller not found")
    availability = db.scalar(
        select(BillerAvailability).where(BillerAvailability.biller_code == biller_code).with_for_update()
    )
    before_enabled = availability.enabled if availability is not None else True
    if availability is None:
        availability = BillerAvailability(
            biller_code=biller_code,
            enabled=data.enabled,
            updated_by=actor.id,
        )
        db.add(availability)
    else:
        availability.enabled = data.enabled
        availability.updated_by = actor.id
    try:
        db.flush()
        audit.record(
            db,
            action="bbps.biller_availability_updated",
            entity_type="bbps_biller",
            entity_id=biller_code,
            actor_user_id=actor.id,
            before={"enabled": before_enabled},
            after={"enabled": data.enabled},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Biller availability changed concurrently; reload and try again") from exc
    return BillerAdminOut(
        code=biller.code,
        name=biller.name,
        category=biller.category,
        customer_reference_label=biller.customer_reference_label,
        enabled=availability.enabled,
    )


def get_provider_config(db: Session) -> ProviderConfigOut:
    settings = get_settings()
    config = db.get(ProviderRuntimeConfig, 1)
    mode = config.provider_mode if config is not None else settings.bbps_provider
    if settings.is_production and mode == "mock":
        mode = "disabled"
    return ProviderConfigOut(
        mode=mode,
        source="database" if config is not None else "environment",
        updated_by=config.updated_by if config is not None else None,
        updated_at=config.updated_at if config is not None else None,
    )


def update_provider_config(
    db: Session,
    *,
    actor: User,
    data: ProviderConfigIn,
    ctx: RequestContext,
) -> ProviderConfigOut:
    settings = get_settings()
    if settings.is_production and data.mode == "mock":
        raise Conflict("The mock BBPS provider cannot be enabled in production")
    config = db.scalar(select(ProviderRuntimeConfig).where(ProviderRuntimeConfig.id == 1).with_for_update())
    before_mode = config.provider_mode if config is not None else settings.bbps_provider
    if data.mode == "disabled":
        unresolved = (
            db.scalar(
                select(func.count())
                .select_from(BbpsPayment)
                .where(BbpsPayment.status.in_(("PENDING", "UNKNOWN", "REFUND_PENDING")))
            )
            or 0
        )
        if unresolved:
            raise Conflict("Resolve pending BBPS payments and refunds before disabling the provider")
    if config is None:
        config = ProviderRuntimeConfig(id=1, provider_mode=data.mode, updated_by=actor.id)
        db.add(config)
    else:
        config.provider_mode = data.mode
        config.updated_by = actor.id
    try:
        db.flush()
        audit.record(
            db,
            action="bbps.provider_mode_updated",
            entity_type="bbps_provider_config",
            entity_id="1",
            actor_user_id=actor.id,
            before={"mode": before_mode},
            after={"mode": data.mode},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Provider configuration changed concurrently; reload and try again") from exc
    return ProviderConfigOut(
        mode=config.provider_mode,
        source="database",
        updated_by=config.updated_by,
        updated_at=config.updated_at,
    )


def fetch_bill(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    data: BillFetchIn,
    ctx: RequestContext,
    provider: BbpsProvider | None = None,
) -> BillFetchOut:
    _require_merchant(db, merchant_id)
    adapter = provider or get_provider(db)
    biller = next((item for item in adapter.billers() if item.code == data.biller_code), None)
    if biller is None:
        raise NotFound("Biller not found")
    if (
        db.scalar(
            select(BillerAvailability.enabled).where(
                BillerAvailability.biller_code == biller.code,
                BillerAvailability.enabled.is_(False),
            )
        )
        is False
    ):
        raise Conflict("This biller is currently unavailable")
    details = adapter.fetch_bill(data.biller_code, data.customer_reference)
    if details.amount_paise <= 0 or details.amount_paise > ledger.MAX_AMOUNT_PAISE:
        raise Conflict("Provider returned an invalid bill amount")
    bill_fetch = BillFetch(
        merchant_id=merchant_id,
        biller_code=biller.code,
        biller_name=biller.name,
        customer_reference_hash=_reference_hash(data.customer_reference),
        bill_reference=details.bill_reference,
        amount_paise=details.amount_paise,
        summary=details.summary[:255],
        expires_at=utcnow() + BILL_FETCH_TTL,
    )
    db.add(bill_fetch)
    db.flush()
    audit.record(
        db,
        action="bbps.bill_fetched",
        entity_type="bbps_bill_fetch",
        entity_id=bill_fetch.id,
        actor_user_id=actor.id,
        merchant_id=merchant_id,
        after={"biller_code": biller.code, "amount_paise": bill_fetch.amount_paise},
        ctx=ctx,
    )
    db.commit()
    return BillFetchOut.model_validate(bill_fetch, from_attributes=True)


def _payment_out(payment: BbpsPayment) -> PaymentOut:
    return PaymentOut(
        id=payment.id,
        biller_code=payment.biller_code,
        biller_name=payment.biller_name,
        bill_reference=payment.bill_reference,
        amount_paise=payment.amount_paise,
        commission_bps=payment.commission_bps,
        commission_paise=payment.commission_paise,
        status=payment.status,
        provider_reference=payment.provider_reference,
        ledger_transaction_id=payment.ledger_transaction_id,
        created_at=payment.created_at,
    )


def _apply_provider_result(
    db: Session,
    *,
    payment_id: uuid.UUID,
    result: ProviderResult,
    actor_user_id: uuid.UUID | None,
    ctx: RequestContext | None,
    event: BbpsWebhookEvent | None = None,
) -> PaymentOut:
    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == payment_id).with_for_update())
    if payment is None:
        raise NotFound("Payment not found")
    desired_status = {"SUCCESS": "SUCCEEDED", "FAILED": "FAILED"}.get(result.status)

    if payment.status in FINAL_PAYMENT_STATUSES:
        if payment.status != desired_status:
            raise Conflict("Provider returned a conflicting final payment status")
        if event is not None:
            db.add(event)
            db.commit()
        return _payment_out(payment)
    if payment.status in {"REFUND_PENDING", "REFUNDED"}:
        raise Conflict("A refund workflow has already started for this payment")

    before = payment.status
    hold = db.get(LedgerHold, payment.hold_id)
    if hold is None:
        raise Conflict("Payment reservation is missing")

    if result.status == "SUCCESS":
        payable = ledger.system_account(db, "SYS:PROVIDER_PAYABLE")
        counter_lines = [ledger.credit(payable.id, payment.amount_paise)]
        if payment.commission_paise:
            expense = ledger.system_account(db, "SYS:COMMISSION_EXPENSE")
            wallet = ledger.ensure_merchant_account(db, payment.merchant_id)
            counter_lines.extend(
                [
                    ledger.debit(expense.id, payment.commission_paise),
                    ledger.credit(wallet.id, payment.commission_paise),
                ]
            )
        txn = ledger.commit_hold(
            db,
            hold_id=hold.id,
            counter_lines=counter_lines,
            kind="BILL_PAYMENT",
            idempotency_key=f"bbps-payment:{payment.id}",
            description=f"BBPS bill payment {payment.biller_code}",
            actor_user_id=actor_user_id,
        )
        payment.status = "SUCCEEDED"
        payment.ledger_transaction_id = txn.id
    elif result.status == "FAILED":
        ledger.release_hold(db, hold_id=hold.id)
        payment.status = "FAILED"
    else:
        payment.status = "UNKNOWN"

    payment.provider_status = result.status
    if result.provider_reference:
        payment.provider_reference = result.provider_reference
    db.flush()
    audit.record(
        db,
        action=f"bbps.payment_{payment.status.lower()}",
        entity_type="bbps_payment",
        entity_id=payment.id,
        actor_user_id=actor_user_id,
        merchant_id=payment.merchant_id,
        before={"status": before},
        after={"status": payment.status, "provider_reference": payment.provider_reference},
        ctx=ctx,
    )
    if event is not None:
        db.add(event)
    db.commit()
    return _payment_out(payment)


def pay_bill(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    bill_fetch_id: uuid.UUID,
    customer_reference: str,
    idempotency_key: str,
    ctx: RequestContext,
    provider: BbpsProvider | None = None,
) -> PaymentOut:
    existing = db.scalar(select(BbpsPayment).where(BbpsPayment.idempotency_key == idempotency_key).with_for_update())
    if existing is not None:
        if existing.merchant_id != merchant_id or existing.bill_fetch_id != bill_fetch_id:
            raise IdempotencyConflict("This idempotency key was already used for a different payment")
        return _payment_out(existing)

    _require_merchant(db, merchant_id)
    bill_fetch = db.scalar(
        select(BillFetch).where(BillFetch.id == bill_fetch_id, BillFetch.merchant_id == merchant_id).with_for_update()
    )
    if bill_fetch is None:
        raise NotFound("Bill fetch not found")
    existing = db.scalar(select(BbpsPayment).where(BbpsPayment.idempotency_key == idempotency_key).with_for_update())
    if existing is not None:
        if existing.merchant_id != merchant_id or existing.bill_fetch_id != bill_fetch_id:
            raise IdempotencyConflict("This idempotency key was already used for a different payment")
        return _payment_out(existing)
    if bill_fetch.consumed_at is not None:
        raise Conflict("This bill fetch has already been used")
    if bill_fetch.expires_at <= utcnow():
        raise Conflict("This bill fetch has expired; fetch the bill again")
    if not hmac.compare_digest(bill_fetch.customer_reference_hash, _reference_hash(customer_reference)):
        raise Conflict("Customer reference does not match the fetched bill")
    if (
        db.scalar(
            select(BillerAvailability.enabled).where(
                BillerAvailability.biller_code == bill_fetch.biller_code,
                BillerAvailability.enabled.is_(False),
            )
        )
        is False
    ):
        raise Conflict("This biller is currently unavailable")
    adapter = provider or get_provider(db)

    rate = db.scalar(select(BillerCommissionRate).where(BillerCommissionRate.biller_code == bill_fetch.biller_code))
    commission_bps = rate.rate_bps if rate is not None else 0
    commission_paise = bill_fetch.amount_paise * commission_bps // 10_000
    payment_id = uuid.uuid4()
    wallet = ledger.ensure_merchant_account(db, merchant_id)
    hold = ledger.reserve(
        db,
        account_id=wallet.id,
        amount_paise=bill_fetch.amount_paise,
        idempotency_key=f"bbps-hold:{payment_id}",
        reference_type="BBPS_PAYMENT",
        reference_id=str(payment_id),
    )
    payment = BbpsPayment(
        id=payment_id,
        bill_fetch_id=bill_fetch.id,
        merchant_id=merchant_id,
        initiated_by=actor.id,
        biller_code=bill_fetch.biller_code,
        biller_name=bill_fetch.biller_name,
        bill_reference=bill_fetch.bill_reference,
        amount_paise=bill_fetch.amount_paise,
        commission_bps=commission_bps,
        commission_paise=commission_paise,
        status="PENDING",
        idempotency_key=idempotency_key,
        hold_id=hold.id,
    )
    bill_fetch.consumed_at = utcnow()
    db.add(payment)
    db.flush()
    audit.record(
        db,
        action="bbps.payment_requested",
        entity_type="bbps_payment",
        entity_id=payment.id,
        actor_user_id=actor.id,
        merchant_id=merchant_id,
        after={"biller_code": payment.biller_code, "amount_paise": payment.amount_paise},
        ctx=ctx,
    )
    db.commit()

    try:
        result = adapter.pay(
            payment.id,
            payment.biller_code,
            customer_reference,
            payment.bill_reference,
            payment.amount_paise,
        )
    except ProviderTimeout:
        result = ProviderResult("UNKNOWN", None)
    return _apply_provider_result(
        db,
        payment_id=payment.id,
        result=result,
        actor_user_id=actor.id,
        ctx=ctx,
    )


def get_payment(db: Session, *, payment_id: uuid.UUID, merchant_id: uuid.UUID | None = None) -> PaymentOut:
    stmt = select(BbpsPayment).where(BbpsPayment.id == payment_id)
    if merchant_id is not None:
        stmt = stmt.where(BbpsPayment.merchant_id == merchant_id)
    payment = db.scalar(stmt)
    if payment is None:
        raise NotFound("Payment not found")
    return _payment_out(payment)


def mark_refund_pending(db: Session, *, payment_id: uuid.UUID) -> BbpsPayment:
    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == payment_id).with_for_update())
    if payment is None:
        raise NotFound("Payment not found")
    if payment.status != "SUCCEEDED" or payment.ledger_transaction_id is None:
        raise Conflict("Only a successful, unreversed payment can be refunded")
    payment.status = "REFUND_PENDING"
    db.flush()
    return payment


def finish_refund(db: Session, *, payment_id: uuid.UUID, successful: bool) -> BbpsPayment:
    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == payment_id).with_for_update())
    if payment is None:
        raise NotFound("Payment not found")
    if payment.status != "REFUND_PENDING":
        raise Conflict("Payment is not awaiting a refund result")
    payment.status = "REFUNDED" if successful else "SUCCEEDED"
    db.flush()
    return payment


def list_payments(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[PaymentOut], int]:
    stmt = select(BbpsPayment)
    if merchant_id is not None:
        stmt = stmt.where(BbpsPayment.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    payments = db.scalars(
        stmt.order_by(BbpsPayment.created_at.desc(), BbpsPayment.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [_payment_out(payment) for payment in payments], total


def inquire_payment(
    db: Session,
    *,
    payment_id: uuid.UUID,
    merchant_id: uuid.UUID | None,
    actor: User,
    ctx: RequestContext,
    provider: BbpsProvider | None = None,
) -> PaymentOut:
    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == payment_id).with_for_update())
    if payment is None or (merchant_id is not None and payment.merchant_id != merchant_id):
        raise NotFound("Payment not found")
    if payment.status in FINAL_PAYMENT_STATUSES:
        return _payment_out(payment)
    if payment.status == "REFUND_PENDING":
        raise Conflict("Payment status is controlled by its refund workflow")
    adapter = provider or get_provider(db)
    try:
        result = adapter.inquire(payment.id, payment.provider_reference)
    except ProviderTimeout:
        result = ProviderResult("UNKNOWN", payment.provider_reference)
    return _apply_provider_result(
        db,
        payment_id=payment.id,
        result=result,
        actor_user_id=actor.id,
        ctx=ctx,
    )


def receive_webhook(
    db: Session,
    *,
    payload: bytes,
    signature: str,
    data: WebhookIn,
    provider: BbpsProvider | None = None,
) -> PaymentOut:
    adapter = provider or get_provider(db)
    if not adapter.verify_webhook(payload, signature):
        raise Forbidden("Invalid provider webhook signature")
    digest = hashlib.sha256(payload).hexdigest()
    existing = db.scalar(select(BbpsWebhookEvent).where(BbpsWebhookEvent.event_id == data.event_id))
    if existing is not None:
        if existing.payload_sha256 != digest:
            raise Conflict("Webhook event id was reused with a different payload")
        return get_payment(db, payment_id=data.payment_id)

    payment = db.scalar(select(BbpsPayment).where(BbpsPayment.id == data.payment_id).with_for_update())
    if payment is None:
        raise NotFound("Payment not found")
    if payment.amount_paise != data.amount_paise:
        raise Conflict("Webhook amount does not match the payment")
    event = BbpsWebhookEvent(
        event_id=data.event_id,
        payment_id=payment.id,
        payload_sha256=digest,
    )
    result = ProviderResult(data.status, data.provider_reference)
    try:
        return _apply_provider_result(
            db,
            payment_id=payment.id,
            result=result,
            actor_user_id=None,
            ctx=None,
            event=event,
        )
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(select(BbpsWebhookEvent).where(BbpsWebhookEvent.event_id == data.event_id))
        if duplicate is None or duplicate.payload_sha256 != digest:
            raise
        return get_payment(db, payment_id=data.payment_id)
