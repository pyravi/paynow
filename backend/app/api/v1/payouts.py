import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Forbidden
from app.modules.payouts import service
from app.modules.payouts.schemas import (
    BeneficiaryOut,
    PayoutConfirmIn,
    PayoutOut,
    PayoutPage,
    PayoutRequestIn,
    PayoutReviewIn,
)

router = APIRouter(tags=["merchant payouts"])

CanRequestOwn = Annotated[Principal, Depends(require_permissions("payouts:request_own"))]
CanReadOwn = Annotated[Principal, Depends(require_permissions("payouts:read_own"))]
CanRead = Annotated[Principal, Depends(require_permissions("payouts:read"))]
CanReview = Annotated[Principal, Depends(require_permissions("payouts:review"))]
CanConfirm = Annotated[Principal, Depends(require_permissions("payouts:confirm"))]
CanRevealBeneficiary = Annotated[Principal, Depends(require_permissions("payouts:beneficiary"))]


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.post("/merchant/payouts", response_model=PayoutOut, status_code=201)
def request_payout(
    body: PayoutRequestIn,
    principal: CanRequestOwn,
    db: DbDep,
    ctx: CtxDep,
) -> PayoutOut:
    return service.create_request(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        data=body,
        ctx=ctx,
    )


@router.get("/merchant/payouts", response_model=PayoutPage)
def my_payouts(
    principal: CanReadOwn,
    db: DbDep,
    status: str | None = Query(None, pattern="^(PENDING|APPROVED|PAID|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PayoutPage:
    items, total = service.list_requests(
        db,
        merchant_id=_merchant_id(principal),
        status=status,
        page=page,
        page_size=page_size,
    )
    return PayoutPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/payouts", response_model=PayoutPage)
def payouts(
    _: CanRead,
    db: DbDep,
    status: str | None = Query(None, pattern="^(PENDING|APPROVED|PAID|REJECTED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PayoutPage:
    items, total = service.list_requests(
        db,
        merchant_id=None,
        status=status,
        page=page,
        page_size=page_size,
    )
    return PayoutPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/payouts/{request_id}/beneficiary", response_model=BeneficiaryOut)
def reveal_beneficiary(
    request_id: uuid.UUID,
    principal: CanRevealBeneficiary,
    db: DbDep,
    ctx: CtxDep,
    response: Response,
) -> BeneficiaryOut:
    response.headers["Cache-Control"] = "no-store"
    return service.get_beneficiary(db, actor=principal.user, request_id=request_id, ctx=ctx)


@router.post("/admin/payouts/{request_id}/approve", response_model=PayoutOut)
def approve_payout(
    request_id: uuid.UUID,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> PayoutOut:
    return service.approve_request(db, actor=principal.user, request_id=request_id, ctx=ctx)


@router.post("/admin/payouts/{request_id}/reject", response_model=PayoutOut)
def reject_payout(
    request_id: uuid.UUID,
    body: PayoutReviewIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> PayoutOut:
    return service.reject_request(
        db,
        actor=principal.user,
        request_id=request_id,
        reason=body.reason,
        ctx=ctx,
    )


@router.post("/admin/payouts/{request_id}/paid", response_model=PayoutOut)
def confirm_payout_paid(
    request_id: uuid.UUID,
    body: PayoutConfirmIn,
    principal: CanConfirm,
    db: DbDep,
    ctx: CtxDep,
) -> PayoutOut:
    return service.confirm_paid(
        db,
        actor=principal.user,
        request_id=request_id,
        bank_utr=body.bank_utr,
        ctx=ctx,
    )
