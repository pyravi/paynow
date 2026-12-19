import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.modules.audit import service as audit
from app.modules.audit.schemas import AuditPage
from app.modules.merchants import service as merchants
from app.modules.merchants.schemas import (
    MerchantCreate,
    MerchantOut,
    MerchantPage,
    MerchantStats,
    MerchantStatus,
    MerchantUpdate,
    StatusChange,
)

router = APIRouter(prefix="/admin", tags=["admin"])

CanRead = Annotated[Principal, Depends(require_permissions("merchants:read"))]
CanCreate = Annotated[Principal, Depends(require_permissions("merchants:create"))]
CanUpdate = Annotated[Principal, Depends(require_permissions("merchants:update"))]
CanStatus = Annotated[Principal, Depends(require_permissions("merchants:status"))]
CanAudit = Annotated[Principal, Depends(require_permissions("audit:read"))]


@router.get("/merchants", response_model=MerchantPage)
def list_merchants(
    _: CanRead,
    db: DbDep,
    q: str | None = Query(None, max_length=100),
    status: MerchantStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> MerchantPage:
    rows, total = merchants.list_merchants(db, q=q, status=status, page=page, page_size=page_size)
    return MerchantPage(
        items=[MerchantOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/merchants/stats", response_model=MerchantStats)
def merchant_stats(_: CanRead, db: DbDep) -> MerchantStats:
    return merchants.stats(db)


@router.post("/merchants", response_model=MerchantOut, status_code=201)
def create_merchant(body: MerchantCreate, principal: CanCreate, db: DbDep, ctx: CtxDep) -> MerchantOut:
    merchant = merchants.create_merchant(db, actor=principal.user, data=body, ctx=ctx)
    return MerchantOut.model_validate(merchant)


@router.patch("/merchants/{merchant_id}", response_model=MerchantOut)
def update_merchant(
    merchant_id: uuid.UUID, body: MerchantUpdate, principal: CanUpdate, db: DbDep, ctx: CtxDep
) -> MerchantOut:
    merchant = merchants.update_merchant(db, actor=principal.user, merchant_id=merchant_id, data=body, ctx=ctx)
    return MerchantOut.model_validate(merchant)


@router.post("/merchants/{merchant_id}/status", response_model=MerchantOut)
def change_status(
    merchant_id: uuid.UUID, body: StatusChange, principal: CanStatus, db: DbDep, ctx: CtxDep
) -> MerchantOut:
    merchant = merchants.change_status(db, actor=principal.user, merchant_id=merchant_id, data=body, ctx=ctx)
    return MerchantOut.model_validate(merchant)


@router.get("/audit-logs", response_model=AuditPage)
def audit_logs(
    _: CanAudit,
    db: DbDep,
    entity_type: str | None = Query(None, max_length=50),
    action: str | None = Query(None, max_length=100),
    merchant_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AuditPage:
    rows, total = audit.list_logs(
        db,
        entity_type=entity_type,
        action=action,
        merchant_id=merchant_id,
        page=page,
        page_size=page_size,
    )
    return AuditPage.model_validate(
        {"items": rows, "total": total, "page": page, "page_size": page_size},
        from_attributes=True,
    )
