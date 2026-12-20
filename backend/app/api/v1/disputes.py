import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Forbidden
from app.modules.disputes import service
from app.modules.disputes.schemas import (
    DisputeIn,
    DisputeOut,
    DisputePage,
    DisputeReviewIn,
    RefundOut,
    RefundPage,
    RefundRequestIn,
    RefundReviewIn,
)

router = APIRouter(tags=["refunds and disputes"])

CanOpenOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("disputes:open_own"))]  # noqa: UP040
CanReadOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("disputes:read_own"))]  # noqa: UP040
CanRefundOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("refunds:request_own"))]  # noqa: UP040
CanRead: TypeAlias = Annotated[Principal, Depends(require_permissions("refunds:read"))]  # noqa: UP040
CanReviewRefund: TypeAlias = Annotated[Principal, Depends(require_permissions("refunds:review"))]  # noqa: UP040
CanReadDisputes: TypeAlias = Annotated[Principal, Depends(require_permissions("disputes:read"))]  # noqa: UP040
CanReviewDispute: TypeAlias = Annotated[Principal, Depends(require_permissions("disputes:review"))]  # noqa: UP040


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.post("/merchant/bbps/payments/{payment_id}/refund-requests", response_model=RefundOut, status_code=201)
def request_refund(
    payment_id: uuid.UUID,
    body: RefundRequestIn,
    principal: CanRefundOwn,
    db: DbDep,
    ctx: CtxDep,
) -> RefundOut:
    return service.request_refund(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        payment_id=payment_id,
        data=body,
        ctx=ctx,
    )


@router.get("/merchant/refunds", response_model=RefundPage)
def merchant_refunds(
    principal: CanReadOwn,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> RefundPage:
    items, total = service.list_refunds(db, merchant_id=_merchant_id(principal), page=page, page_size=page_size)
    return RefundPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/refunds", response_model=RefundPage)
def refunds(
    _: CanRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> RefundPage:
    items, total = service.list_refunds(db, merchant_id=None, page=page, page_size=page_size)
    return RefundPage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/refunds/{refund_id}/approve", response_model=RefundOut)
def approve_refund(
    refund_id: uuid.UUID,
    principal: CanReviewRefund,
    db: DbDep,
    ctx: CtxDep,
) -> RefundOut:
    return service.approve_refund(db, actor=principal.user, refund_id=refund_id, ctx=ctx)


@router.post("/admin/refunds/{refund_id}/inquire", response_model=RefundOut)
def inquire_refund(
    refund_id: uuid.UUID,
    principal: CanReviewRefund,
    db: DbDep,
    ctx: CtxDep,
) -> RefundOut:
    return service.inquire_refund(db, actor=principal.user, refund_id=refund_id, ctx=ctx)


@router.post("/admin/refunds/{refund_id}/reject", response_model=RefundOut)
def reject_refund(
    refund_id: uuid.UUID,
    body: RefundReviewIn,
    principal: CanReviewRefund,
    db: DbDep,
    ctx: CtxDep,
) -> RefundOut:
    return service.reject_refund(db, actor=principal.user, refund_id=refund_id, reason=body.reason, ctx=ctx)


@router.post("/merchant/disputes", response_model=DisputeOut, status_code=201)
def open_dispute(
    body: DisputeIn,
    principal: CanOpenOwn,
    db: DbDep,
    ctx: CtxDep,
) -> DisputeOut:
    return service.open_dispute(db, actor=principal.user, merchant_id=_merchant_id(principal), data=body, ctx=ctx)


@router.get("/merchant/disputes", response_model=DisputePage)
def merchant_disputes(
    principal: CanReadOwn,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> DisputePage:
    items, total = service.list_disputes(db, merchant_id=_merchant_id(principal), page=page, page_size=page_size)
    return DisputePage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/disputes", response_model=DisputePage)
def disputes(
    _: CanReadDisputes,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> DisputePage:
    items, total = service.list_disputes(db, merchant_id=None, page=page, page_size=page_size)
    return DisputePage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/disputes/{dispute_id}/review", response_model=DisputeOut)
def review_dispute(
    dispute_id: uuid.UUID,
    body: DisputeReviewIn,
    principal: CanReviewDispute,
    db: DbDep,
    ctx: CtxDep,
) -> DisputeOut:
    return service.review_dispute(db, actor=principal.user, dispute_id=dispute_id, data=body, ctx=ctx)
