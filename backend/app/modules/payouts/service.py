import base64
import hashlib
import uuid

from cryptography.fernet import Fernet
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, IdempotencyConflict, NotFound
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity.models import User
from app.modules.kyc.models import KycCase
from app.modules.ledger import service as ledger
from app.modules.merchants.models import Merchant
from app.modules.payouts.models import MerchantPayoutRequest
from app.modules.payouts.schemas import BeneficiaryOut, PayoutOut, PayoutRequestIn


def _account_cipher() -> Fernet:
    key = hashlib.sha256(f"payout-bank-account:{get_settings().app_secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def _merchant(db: Session, merchant_id: uuid.UUID) -> Merchant:
    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise NotFound("Merchant not found")
    return merchant


def _out(db: Session, item: MerchantPayoutRequest) -> PayoutOut:
    merchant = _merchant(db, item.merchant_id)
    return PayoutOut(
        id=item.id,
        merchant_id=merchant.id,
        merchant_code=merchant.code,
        merchant_name=merchant.legal_name,
        amount_paise=item.amount_paise,
        beneficiary_name=item.beneficiary_name,
        account_last4=item.account_last4,
        ifsc=item.ifsc,
        status=item.status,
        bank_utr=item.bank_utr,
        approved_at=item.approved_at,
        paid_at=item.paid_at,
        reviewed_at=item.reviewed_at,
        review_reason=item.review_reason,
        created_at=item.created_at,
    )


def _same_request(
    item: MerchantPayoutRequest,
    actor: User,
    merchant_id: uuid.UUID,
    data: PayoutRequestIn,
    amount_paise: int,
) -> bool:
    account_number = _account_cipher().decrypt(item.account_number_encrypted.encode()).decode()
    return (
        item.requested_by == actor.id
        and item.merchant_id == merchant_id
        and item.amount_paise == amount_paise
        and item.beneficiary_name == data.beneficiary_name
        and account_number == data.account_number
        and item.ifsc == data.ifsc
    )


def create_request(
    db: Session,
    *,
    actor: User,
    merchant_id: uuid.UUID,
    data: PayoutRequestIn,
    ctx: RequestContext,
) -> PayoutOut:
    amount_paise = int(data.amount_rupees * 100)
    if amount_paise <= 0 or amount_paise > 10**13:
        raise Conflict("Payout amount is outside the allowed limit")
    existing = db.scalar(
        select(MerchantPayoutRequest).where(MerchantPayoutRequest.idempotency_key == data.idempotency_key)
    )
    if existing is not None:
        if not _same_request(existing, actor, merchant_id, data, amount_paise):
            raise IdempotencyConflict("This idempotency key was already used for a different payout")
        return _out(db, existing)

    merchant = _merchant(db, merchant_id)
    if merchant.status != "ACTIVE":
        raise Forbidden("Only active merchants can request a payout")
    latest_kyc = db.scalar(
        select(KycCase).where(KycCase.merchant_id == merchant_id).order_by(KycCase.version.desc()).limit(1)
    )
    if latest_kyc is None or latest_kyc.status != "APPROVED":
        raise Conflict("Merchant KYC must be approved before requesting a payout")

    wallet = ledger.ensure_merchant_account(db, merchant_id)
    request_id = uuid.uuid4()
    hold = ledger.reserve(
        db,
        account_id=wallet.id,
        amount_paise=amount_paise,
        idempotency_key=f"merchant-payout:{request_id}",
        reference_type="MERCHANT_PAYOUT",
        reference_id=str(request_id),
    )
    item = MerchantPayoutRequest(
        id=request_id,
        merchant_id=merchant_id,
        requested_by=actor.id,
        amount_paise=amount_paise,
        beneficiary_name=data.beneficiary_name,
        account_number_encrypted=_account_cipher().encrypt(data.account_number.encode()).decode(),
        account_last4=data.account_number[-4:],
        ifsc=data.ifsc,
        hold_id=hold.id,
        idempotency_key=data.idempotency_key,
        status="PENDING",
    )
    try:
        db.add(item)
        db.flush()
        audit.record(
            db,
            action="merchant_payout.requested",
            entity_type="merchant_payout",
            entity_id=item.id,
            actor_user_id=actor.id,
            merchant_id=merchant_id,
            after={
                "amount_paise": amount_paise,
                "account_last4": item.account_last4,
                "status": item.status,
            },
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(MerchantPayoutRequest).where(MerchantPayoutRequest.idempotency_key == data.idempotency_key)
        )
        if existing is not None and _same_request(existing, actor, merchant_id, data, amount_paise):
            return _out(db, existing)
        raise Conflict("Payout request could not be saved; retry with a new request key") from exc
    return _out(db, item)


def list_requests(
    db: Session,
    *,
    merchant_id: uuid.UUID | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[PayoutOut], int]:
    stmt = select(MerchantPayoutRequest)
    if merchant_id is not None:
        stmt = stmt.where(MerchantPayoutRequest.merchant_id == merchant_id)
    if status:
        stmt = stmt.where(MerchantPayoutRequest.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(MerchantPayoutRequest.created_at.desc(), MerchantPayoutRequest.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_out(db, item) for item in items], total


def get_beneficiary(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    ctx: RequestContext,
) -> BeneficiaryOut:
    item = db.get(MerchantPayoutRequest, request_id)
    if item is None:
        raise NotFound("Payout request not found")
    audit.record(
        db,
        action="merchant_payout.beneficiary_revealed",
        entity_type="merchant_payout",
        entity_id=item.id,
        actor_user_id=actor.id,
        merchant_id=item.merchant_id,
        meta={"account_last4": item.account_last4},
        ctx=ctx,
    )
    db.commit()
    return BeneficiaryOut(
        beneficiary_name=item.beneficiary_name,
        account_number=_account_cipher().decrypt(item.account_number_encrypted.encode()).decode(),
        ifsc=item.ifsc,
    )


def approve_request(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    ctx: RequestContext,
) -> PayoutOut:
    item = db.scalar(select(MerchantPayoutRequest).where(MerchantPayoutRequest.id == request_id).with_for_update())
    if item is None:
        raise NotFound("Payout request not found")
    if item.status != "PENDING":
        raise Conflict("Only a pending payout request can be approved")
    merchant = _merchant(db, item.merchant_id)
    if merchant.status != "ACTIVE":
        raise Conflict("Payouts can only be approved for an active merchant")
    latest_kyc = db.scalar(
        select(KycCase).where(KycCase.merchant_id == item.merchant_id).order_by(KycCase.version.desc()).limit(1)
    )
    if latest_kyc is None or latest_kyc.status != "APPROVED":
        raise Conflict("Merchant KYC must remain approved until payout approval")
    item.status = "APPROVED"
    item.approved_by = actor.id
    item.approved_at = utcnow()
    db.flush()
    audit.record(
        db,
        action="merchant_payout.approved",
        entity_type="merchant_payout",
        entity_id=item.id,
        actor_user_id=actor.id,
        merchant_id=item.merchant_id,
        before={"status": "PENDING"},
        after={"status": "APPROVED", "amount_paise": item.amount_paise},
        ctx=ctx,
    )
    db.commit()
    return _out(db, item)


def reject_request(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    reason: str,
    ctx: RequestContext,
) -> PayoutOut:
    item = db.scalar(select(MerchantPayoutRequest).where(MerchantPayoutRequest.id == request_id).with_for_update())
    if item is None:
        raise NotFound("Payout request not found")
    if item.status != "PENDING":
        raise Conflict("Only a pending payout request can be rejected")
    before = {"status": item.status}
    ledger.release_hold(db, hold_id=item.hold_id)
    item.status = "REJECTED"
    item.reviewed_by = actor.id
    item.reviewed_at = utcnow()
    item.review_reason = reason
    db.flush()
    audit.record(
        db,
        action="merchant_payout.rejected",
        entity_type="merchant_payout",
        entity_id=item.id,
        actor_user_id=actor.id,
        merchant_id=item.merchant_id,
        before=before,
        after={"status": "REJECTED"},
        meta={"reason": reason},
        ctx=ctx,
    )
    db.commit()
    return _out(db, item)


def confirm_paid(
    db: Session,
    *,
    actor: User,
    request_id: uuid.UUID,
    bank_utr: str,
    ctx: RequestContext,
) -> PayoutOut:
    item = db.scalar(select(MerchantPayoutRequest).where(MerchantPayoutRequest.id == request_id).with_for_update())
    if item is None:
        raise NotFound("Payout request not found")
    if item.status == "PAID":
        if item.bank_utr == bank_utr:
            return _out(db, item)
        raise Conflict("This payout was already recorded with a different bank reference")
    if item.status != "APPROVED":
        raise Conflict("Only an approved payout can be marked paid")
    if item.approved_by == actor.id:
        raise Forbidden("The operator who approved the payout cannot confirm its bank transfer")

    clearing = ledger.system_account(db, "SYS:FUNDING_CLEARING")
    transaction = ledger.commit_hold(
        db,
        hold_id=item.hold_id,
        counter_lines=[ledger.credit(clearing.id, item.amount_paise)],
        kind="MERCHANT_PAYOUT",
        idempotency_key=f"merchant-payout-paid:{item.id}",
        description=f"Manual merchant payout {bank_utr}",
        actor_user_id=actor.id,
    )
    item.status = "PAID"
    item.bank_utr = bank_utr
    item.paid_by = actor.id
    item.paid_at = utcnow()
    item.reviewed_by = actor.id
    item.reviewed_at = item.paid_at
    db.flush()
    audit.record(
        db,
        action="merchant_payout.paid",
        entity_type="merchant_payout",
        entity_id=item.id,
        actor_user_id=actor.id,
        merchant_id=item.merchant_id,
        before={"status": "APPROVED"},
        after={
            "status": "PAID",
            "bank_utr": bank_utr,
            "ledger_transaction_id": str(transaction.id),
            "account_last4": item.account_last4,
        },
        ctx=ctx,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("This bank reference has already been used") from exc
    return _out(db, item)
