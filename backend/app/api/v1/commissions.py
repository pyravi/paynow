import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Forbidden
from app.modules.commissions import service
from app.modules.commissions.schemas import (
    CommissionPage,
    CommissionRateIn,
    CommissionRateOut,
    CommissionRecordPage,
)

router = APIRouter(tags=["commissions"])

CanReadOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("commissions:read_own"))]  # noqa: UP040
CanRead: TypeAlias = Annotated[Principal, Depends(require_permissions("commissions:read"))]  # noqa: UP040
CanManage: TypeAlias = Annotated[Principal, Depends(require_permissions("commissions:manage"))]  # noqa: UP040


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.get("/merchant/commissions", response_model=CommissionRecordPage)
def own_commissions(
    principal: CanReadOwn,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> CommissionRecordPage:
    items, total = service.list_records(db, merchant_id=_merchant_id(principal), page=page, page_size=page_size)
    return CommissionRecordPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/commissions/rates", response_model=CommissionPage)
def commission_rates(_: CanRead, db: DbDep) -> CommissionPage:
    return CommissionPage(items=service.list_rates(db))


@router.put("/admin/commissions/rates/{biller_code}", response_model=CommissionRateOut)
def update_commission_rate(
    biller_code: str,
    body: CommissionRateIn,
    principal: CanManage,
    db: DbDep,
    ctx: CtxDep,
) -> CommissionRateOut:
    return service.update_rate(db, actor=principal.user, biller_code=biller_code, data=body, ctx=ctx)


@router.get("/admin/commissions/records", response_model=CommissionRecordPage)
def commission_records(
    _: CanRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> CommissionRecordPage:
    items, total = service.list_records(db, merchant_id=None, page=page, page_size=page_size)
    return CommissionRecordPage(items=items, total=total, page=page, page_size=page_size)
