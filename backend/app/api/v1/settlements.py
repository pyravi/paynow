import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.modules.settlements import service
from app.modules.settlements.schemas import (
    SettlementOut,
    SettlementPage,
    SettlementRejectIn,
    SettlementRequestIn,
    SettlementReviewIn,
)

router = APIRouter(tags=["settlements"])

CanRead: TypeAlias = Annotated[Principal, Depends(require_permissions("settlements:read"))]  # noqa: UP040
CanRequest: TypeAlias = Annotated[Principal, Depends(require_permissions("settlements:request"))]  # noqa: UP040
CanReview: TypeAlias = Annotated[Principal, Depends(require_permissions("settlements:review"))]  # noqa: UP040


@router.get("/admin/settlements", response_model=SettlementPage)
def list_settlements(
    _: CanRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> SettlementPage:
    items, total = service.list_requests(db, page=page, page_size=page_size)
    return SettlementPage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/settlements", response_model=SettlementOut, status_code=201)
def create_settlement(
    body: SettlementRequestIn,
    principal: CanRequest,
    db: DbDep,
    ctx: CtxDep,
) -> SettlementOut:
    return service.create_request(db, actor=principal.user, data=body, ctx=ctx)


@router.post("/admin/settlements/{settlement_id}/confirm", response_model=SettlementOut)
def confirm_settlement(
    settlement_id: uuid.UUID,
    body: SettlementReviewIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> SettlementOut:
    return service.settle_request(
        db,
        actor=principal.user,
        settlement_id=settlement_id,
        bank_utr=body.bank_utr,
        ctx=ctx,
    )


@router.post("/admin/settlements/{settlement_id}/reject", response_model=SettlementOut)
def reject_settlement(
    settlement_id: uuid.UUID,
    body: SettlementRejectIn,
    principal: CanReview,
    db: DbDep,
    ctx: CtxDep,
) -> SettlementOut:
    return service.reject_request(
        db,
        actor=principal.user,
        settlement_id=settlement_id,
        reason=body.reason,
        ctx=ctx,
    )
