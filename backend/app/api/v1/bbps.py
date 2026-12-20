import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Header, Query, Request

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import Forbidden
from app.modules.bbps import service
from app.modules.bbps.schemas import (
    BillerAdminOut,
    BillerAvailabilityIn,
    BillerOut,
    BillFetchIn,
    BillFetchOut,
    PaymentIn,
    PaymentOut,
    PaymentPage,
    ProviderConfigIn,
    ProviderConfigOut,
    WebhookIn,
)

router = APIRouter(tags=["bbps"])

CanReadOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("bbps:read_own"))]  # noqa: UP040
CanPayOwn: TypeAlias = Annotated[Principal, Depends(require_permissions("bbps:pay_own"))]  # noqa: UP040
CanAdminRead: TypeAlias = Annotated[Principal, Depends(require_permissions("bbps:read"))]  # noqa: UP040
CanManageBillers: TypeAlias = Annotated[Principal, Depends(require_permissions("bbps:biller_manage"))]  # noqa: UP040
CanReadProvider: TypeAlias = Annotated[Principal, Depends(require_permissions("providers:read"))]  # noqa: UP040
CanManageProvider: TypeAlias = Annotated[Principal, Depends(require_permissions("providers:manage"))]  # noqa: UP040


def _merchant_id(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.get("/merchant/bbps/categories", response_model=list[str])
def merchant_biller_categories(_: CanReadOwn, db: DbDep) -> list[str]:
    return service.list_categories(db)


@router.get("/merchant/bbps/billers", response_model=list[BillerOut])
def merchant_billers(_: CanReadOwn, db: DbDep, category: str | None = Query(None, max_length=80)) -> list[BillerOut]:
    return service.list_billers(category, db=db)


@router.post("/merchant/bbps/bill-fetches", response_model=BillFetchOut, status_code=201)
def fetch_bill(body: BillFetchIn, principal: CanPayOwn, db: DbDep, ctx: CtxDep) -> BillFetchOut:
    return service.fetch_bill(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        data=body,
        ctx=ctx,
    )


@router.post("/merchant/bbps/payments", response_model=PaymentOut, status_code=201)
def pay_bill(body: PaymentIn, principal: CanPayOwn, db: DbDep, ctx: CtxDep) -> PaymentOut:
    return service.pay_bill(
        db,
        actor=principal.user,
        merchant_id=_merchant_id(principal),
        bill_fetch_id=body.bill_fetch_id,
        customer_reference=body.customer_reference,
        idempotency_key=body.idempotency_key,
        ctx=ctx,
    )


@router.get("/merchant/bbps/payments", response_model=PaymentPage)
def merchant_payments(
    principal: CanReadOwn,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaymentPage:
    items, total = service.list_payments(
        db,
        merchant_id=_merchant_id(principal),
        page=page,
        page_size=page_size,
    )
    return PaymentPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/merchant/bbps/payments/{payment_id}", response_model=PaymentOut)
def merchant_payment(payment_id: uuid.UUID, principal: CanReadOwn, db: DbDep) -> PaymentOut:
    return service.get_payment(db, payment_id=payment_id, merchant_id=_merchant_id(principal))


@router.post("/merchant/bbps/payments/{payment_id}/inquire", response_model=PaymentOut)
def inquire_merchant_payment(payment_id: uuid.UUID, principal: CanReadOwn, db: DbDep, ctx: CtxDep) -> PaymentOut:
    return service.inquire_payment(
        db,
        payment_id=payment_id,
        merchant_id=_merchant_id(principal),
        actor=principal.user,
        ctx=ctx,
    )


@router.get("/admin/bbps/categories", response_model=list[str])
def admin_biller_categories(_: CanAdminRead, db: DbDep) -> list[str]:
    return service.list_categories(db)


@router.get("/admin/bbps/billers", response_model=list[BillerAdminOut])
def admin_billers(
    _: CanAdminRead, db: DbDep, category: str | None = Query(None, max_length=80)
) -> list[BillerAdminOut]:
    return service.list_admin_billers(db, category)


@router.patch("/admin/bbps/billers/{biller_code}", response_model=BillerAdminOut)
def update_biller_availability(
    biller_code: str,
    body: BillerAvailabilityIn,
    principal: CanManageBillers,
    db: DbDep,
    ctx: CtxDep,
) -> BillerAdminOut:
    return service.set_biller_availability(
        db,
        actor=principal.user,
        biller_code=biller_code,
        data=body,
        ctx=ctx,
    )


@router.get("/admin/providers/config", response_model=ProviderConfigOut)
def provider_config(_: CanReadProvider, db: DbDep) -> ProviderConfigOut:
    return service.get_provider_config(db)


@router.put("/admin/providers/config", response_model=ProviderConfigOut)
def update_provider_config(
    body: ProviderConfigIn,
    principal: CanManageProvider,
    db: DbDep,
    ctx: CtxDep,
) -> ProviderConfigOut:
    return service.update_provider_config(db, actor=principal.user, data=body, ctx=ctx)


@router.get("/admin/bbps/payments", response_model=PaymentPage)
def admin_payments(
    _: CanAdminRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaymentPage:
    items, total = service.list_payments(db, merchant_id=None, page=page, page_size=page_size)
    return PaymentPage(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/bbps/payments/{payment_id}/inquire", response_model=PaymentOut)
def inquire_admin_payment(payment_id: uuid.UUID, principal: CanAdminRead, db: DbDep, ctx: CtxDep) -> PaymentOut:
    return service.inquire_payment(
        db,
        payment_id=payment_id,
        merchant_id=None,
        actor=principal.user,
        ctx=ctx,
    )


@router.post("/provider/webhooks/mock", response_model=PaymentOut)
async def mock_provider_webhook(
    request: Request,
    body: WebhookIn,
    db: DbDep,
    signature: Annotated[str, Header(alias="X-BBPS-Signature")],
) -> PaymentOut:
    payload = await request.body()
    return service.receive_webhook(db, payload=payload, signature=signature, data=body)
