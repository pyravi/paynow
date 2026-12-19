import uuid

from fastapi import APIRouter

from app.api.deps import CtxDep, DbDep, PrincipalDep
from app.core.errors import Forbidden
from app.modules.merchants import service as merchants
from app.modules.merchants.schemas import MerchantOut, ProfileIn

router = APIRouter(tags=["merchant"])


@router.get("/merchants/{merchant_id}", response_model=MerchantOut)
def get_merchant(merchant_id: uuid.UUID, principal: PrincipalDep, db: DbDep) -> MerchantOut:
    """Shared read endpoint with tenant scoping: admins (merchants:read) or the merchant's own users."""
    is_admin = principal.is_admin
    if is_admin and "merchants:read" not in principal.permissions:
        raise Forbidden("You do not have permission to perform this action")
    merchant = merchants.get_for_principal(
        db, merchant_id=merchant_id, own_merchant_id=principal.merchant_id, is_admin=is_admin
    )
    return MerchantOut.model_validate(merchant)


@router.get("/merchant/profile", response_model=MerchantOut)
def my_merchant(principal: PrincipalDep, db: DbDep) -> MerchantOut:
    if principal.merchant_id is None or "profile:read_own" not in principal.permissions:
        raise Forbidden("A merchant account is required")
    merchant = merchants.get_for_principal(
        db, merchant_id=principal.merchant_id, own_merchant_id=principal.merchant_id, is_admin=False
    )
    return MerchantOut.model_validate(merchant)


@router.patch("/merchant/profile", response_model=MerchantOut)
def update_my_profile(body: ProfileIn, principal: PrincipalDep, db: DbDep, ctx: CtxDep) -> MerchantOut:
    if principal.merchant_id is None or "profile:update_own" not in principal.permissions:
        raise Forbidden("You do not have permission to perform this action")
    merchant = merchants.update_own_profile(
        db, actor=principal.user, merchant_id=principal.merchant_id, data=body, ctx=ctx
    )
    return MerchantOut.model_validate(merchant)
