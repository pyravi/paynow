import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.modules.identity import admin_service
from app.modules.identity.admin_schemas import (
    AdminUserOut,
    AdminUserPage,
    PermissionOut,
    RoleOut,
    RolePermissionsIn,
    UserRolesIn,
)

router = APIRouter(prefix="/admin/access", tags=["access-control"])

CanManageAccess: TypeAlias = Annotated[Principal, Depends(require_permissions("access:manage"))]  # noqa: UP040


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: CanManageAccess, db: DbDep) -> list[RoleOut]:
    return admin_service.list_roles(db)


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: CanManageAccess, db: DbDep) -> list[PermissionOut]:
    return admin_service.list_permissions(db)


@router.put("/roles/{role_id}/permissions", response_model=RoleOut)
def update_role_permissions(
    role_id: uuid.UUID,
    body: RolePermissionsIn,
    principal: CanManageAccess,
    db: DbDep,
    ctx: CtxDep,
) -> RoleOut:
    return admin_service.update_role_permissions(
        db,
        actor=principal.user,
        role_id=role_id,
        permission_codes=body.permission_codes,
        ctx=ctx,
    )


@router.get("/users", response_model=AdminUserPage)
def list_admin_users(
    _: CanManageAccess,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AdminUserPage:
    items, total = admin_service.list_admin_users(db, page=page, page_size=page_size)
    return AdminUserPage(items=items, total=total, page=page, page_size=page_size)


@router.put("/users/{user_id}/roles", response_model=AdminUserOut)
def update_admin_user_roles(
    user_id: uuid.UUID,
    body: UserRolesIn,
    principal: CanManageAccess,
    db: DbDep,
    ctx: CtxDep,
) -> AdminUserOut:
    return admin_service.update_admin_user_roles(
        db,
        actor=principal.user,
        user_id=user_id,
        role_codes=body.role_codes,
        ctx=ctx,
    )
