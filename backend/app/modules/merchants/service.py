import secrets
import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity import service as identity
from app.modules.identity.models import User
from app.modules.ledger import service as ledger
from app.modules.merchants import repository as repo
from app.modules.merchants.models import Merchant, MerchantProfile, MerchantUser
from app.modules.merchants.schemas import (
    MerchantCreate,
    MerchantStats,
    MerchantUpdate,
    ProfileIn,
    StatusChange,
)

# Allowed lifecycle moves. CLOSED is terminal.
TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"ACTIVE", "CLOSED"},
    "ACTIVE": {"SUSPENDED", "CLOSED"},
    "SUSPENDED": {"ACTIVE", "CLOSED"},
    "CLOSED": set(),
}
REASON_REQUIRED = {"SUSPENDED", "CLOSED"}


def snapshot(m: Merchant) -> dict[str, Any]:
    p = m.profile
    return {
        "code": m.code,
        "legal_name": m.legal_name,
        "trade_name": m.trade_name,
        "email": m.email,
        "mobile": m.mobile,
        "status": m.status,
        "profile": {
            "contact_person": p.contact_person,
            "address_line1": p.address_line1,
            "city": p.city,
            "state": p.state,
            "pincode": p.pincode,
        }
        if p
        else None,
    }


def _load(db: Session, merchant_id: uuid.UUID) -> Merchant:
    merchant = repo.get(db, merchant_id)
    if merchant is None:
        raise NotFound("Merchant not found")
    return merchant


def create_merchant(db: Session, *, actor: User, data: MerchantCreate, ctx: RequestContext) -> Merchant:
    try:
        merchant = Merchant(
            code=repo.next_code(db),
            legal_name=data.legal_name,
            trade_name=data.trade_name,
            email=str(data.email),
            mobile=data.mobile,
            created_by=actor.id,
            status="PENDING",
        )
        merchant.profile = MerchantProfile(**(data.profile.model_dump() if data.profile else {}))
        db.add(merchant)
        db.flush()
        owner = identity.create_user(
            db,
            email=str(data.owner.email),
            full_name=data.owner.full_name,
            mobile=data.owner.mobile,
            password=data.owner.password or secrets.token_urlsafe(32),
            user_type="MERCHANT",
            role_codes=["MERCHANT_OWNER"],
        )
        db.add(MerchantUser(merchant_id=merchant.id, user_id=owner.id, member_role="OWNER"))
        ledger.ensure_merchant_account(db, merchant.id)
        audit.record(
            db,
            action="merchant.created",
            entity_type="merchant",
            entity_id=merchant.id,
            actor_user_id=actor.id,
            merchant_id=merchant.id,
            after=snapshot(merchant),
            meta={"owner_user_id": str(owner.id)},
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()  # merchant row, owner user and audit row are all discarded together
        raise Conflict("A merchant or user with this email or mobile already exists") from exc
    return merchant


def update_merchant(
    db: Session, *, actor: User, merchant_id: uuid.UUID, data: MerchantUpdate, ctx: RequestContext
) -> Merchant:
    merchant = _load(db, merchant_id)
    before = snapshot(merchant)
    changes = data.model_dump(exclude_unset=True, exclude={"profile"})
    try:
        for field, value in changes.items():
            if value is None and field in {"legal_name", "email", "mobile"}:
                continue  # required fields cannot be cleared
            setattr(merchant, field, str(value) if field == "email" else value)
        if data.profile is not None:
            _apply_profile(merchant, data.profile)
        db.flush()
        audit.record(
            db,
            action="merchant.updated",
            entity_type="merchant",
            entity_id=merchant.id,
            actor_user_id=actor.id,
            merchant_id=merchant.id,
            before=before,
            after=snapshot(merchant),
            ctx=ctx,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Another merchant already uses this email") from exc
    return merchant


def _apply_profile(merchant: Merchant, data: ProfileIn) -> None:
    if merchant.profile is None:
        merchant.profile = MerchantProfile(merchant_id=merchant.id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(merchant.profile, field, value)


def change_status(
    db: Session, *, actor: User, merchant_id: uuid.UUID, data: StatusChange, ctx: RequestContext
) -> Merchant:
    merchant = _load(db, merchant_id)
    if data.status == merchant.status:
        raise Conflict(f"Merchant is already {merchant.status}")
    if data.status not in TRANSITIONS[merchant.status]:
        raise Conflict(f"Cannot move merchant from {merchant.status} to {data.status}")
    if data.status in REASON_REQUIRED and not data.reason:
        raise Conflict(f"A reason is required when setting status to {data.status}")
    before = snapshot(merchant)
    merchant.status = data.status
    merchant.status_reason = data.reason
    merchant.status_changed_at = utcnow()
    db.flush()
    audit.record(
        db,
        action="merchant.status_changed",
        entity_type="merchant",
        entity_id=merchant.id,
        actor_user_id=actor.id,
        merchant_id=merchant.id,
        before=before,
        after=snapshot(merchant),
        meta={"reason": data.reason},
        ctx=ctx,
    )
    db.commit()
    return merchant


def list_merchants(
    db: Session, *, q: str | None, status: str | None, page: int, page_size: int
) -> tuple[list[Merchant], int]:
    return repo.search(db, q=q, status=status, page=page, page_size=page_size)


def stats(db: Session) -> MerchantStats:
    by_status = repo.count_by_status(db)
    return MerchantStats(total=sum(by_status.values()), by_status=by_status)


# ---- tenant scoping -------------------------------------------------------------------------


def membership_merchant_id(db: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    link = repo.get_membership(db, user_id)
    return link.merchant_id if link else None


def get_for_principal(
    db: Session, *, merchant_id: uuid.UUID, own_merchant_id: uuid.UUID | None, is_admin: bool
) -> Merchant:
    """Admins may read any merchant; merchant users only their own.

    Another tenant's record answers 404, not 403, so its existence is not revealed.
    """
    if not is_admin and merchant_id != own_merchant_id:
        raise NotFound("Merchant not found")
    return _load(db, merchant_id)


def update_own_profile(
    db: Session, *, actor: User, merchant_id: uuid.UUID, data: ProfileIn, ctx: RequestContext
) -> Merchant:
    merchant = _load(db, merchant_id)
    if merchant.status == "CLOSED":
        raise Forbidden("This merchant account is closed")
    before = snapshot(merchant)
    _apply_profile(merchant, data)
    db.flush()
    audit.record(
        db,
        action="merchant.profile_updated",
        entity_type="merchant",
        entity_id=merchant.id,
        actor_user_id=actor.id,
        merchant_id=merchant.id,
        before=before,
        after=snapshot(merchant),
        ctx=ctx,
    )
    db.commit()
    return merchant
