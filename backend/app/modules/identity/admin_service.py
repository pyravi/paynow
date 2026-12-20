import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.context import RequestContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.modules.audit import service as audit
from app.modules.identity.admin_schemas import AdminUserOut, PermissionOut, RoleOut
from app.modules.identity.models import Permission, Role, User, user_roles


def list_roles(db: Session) -> list[RoleOut]:
    roles = db.scalars(select(Role).options(selectinload(Role.permissions)).order_by(Role.code)).all()
    return [
        RoleOut(
            id=role.id,
            code=role.code,
            name=role.name,
            user_type=role.user_type,
            permission_codes=sorted(permission.code for permission in role.permissions),
            editable=role.code != "SUPER_ADMIN",
        )
        for role in roles
    ]


def list_permissions(db: Session) -> list[PermissionOut]:
    rows = db.scalars(select(Permission).order_by(Permission.code)).all()
    return [PermissionOut(code=row.code, description=row.description) for row in rows]


def list_admin_users(db: Session, *, page: int, page_size: int) -> tuple[list[AdminUserOut], int]:
    stmt = select(User).where(User.user_type == "ADMIN").options(selectinload(User.roles))
    total = db.scalar(select(func.count()).select_from(User).where(User.user_type == "ADMIN")) or 0
    users = db.scalars(stmt.order_by(User.email, User.id).offset((page - 1) * page_size).limit(page_size)).all()
    return [
        AdminUserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role_codes=sorted(role.code for role in user.roles),
        )
        for user in users
    ], total


def update_role_permissions(
    db: Session,
    *,
    actor: User,
    role_id: uuid.UUID,
    permission_codes: list[str],
    ctx: RequestContext,
) -> RoleOut:
    role = db.scalar(select(Role).where(Role.id == role_id).with_for_update().options(selectinload(Role.permissions)))
    if role is None:
        raise NotFound("Role not found")
    if role.code == "SUPER_ADMIN":
        raise Forbidden("The built-in Super Admin permissions cannot be changed")
    normalized_codes = set(permission_codes)
    if len(normalized_codes) != len(permission_codes):
        raise Conflict("Permission codes must not contain duplicates")
    permissions = list(db.scalars(select(Permission).where(Permission.code.in_(normalized_codes))).all())
    if len(permissions) != len(normalized_codes):
        raise Conflict("One or more permission codes are unknown")
    wrong_type = [
        permission.code for permission in permissions if (role.user_type == "ADMIN") == permission.code.endswith("_own")
    ]
    if wrong_type:
        raise Conflict("Permissions for the other user type cannot be assigned to this role")
    if "access:manage" in normalized_codes:
        raise Conflict("Access-control management is reserved for the built-in Super Admin role")

    before_codes = sorted(permission.code for permission in role.permissions)
    role.permissions = permissions
    db.flush()
    audit.record(
        db,
        action="access.role_permissions_updated",
        entity_type="role",
        entity_id=role.id,
        actor_user_id=actor.id,
        before={"permission_codes": before_codes},
        after={"permission_codes": sorted(normalized_codes)},
        ctx=ctx,
    )
    db.commit()
    return RoleOut(
        id=role.id,
        code=role.code,
        name=role.name,
        user_type=role.user_type,
        permission_codes=sorted(permission.code for permission in role.permissions),
        editable=True,
    )


def update_admin_user_roles(
    db: Session,
    *,
    actor: User,
    user_id: uuid.UUID,
    role_codes: list[str],
    ctx: RequestContext,
) -> AdminUserOut:
    super_admin_role = db.scalar(select(Role).where(Role.code == "SUPER_ADMIN").with_for_update())
    if super_admin_role is None:
        raise Conflict("The built-in Super Admin role is missing")
    user = db.scalar(select(User).where(User.id == user_id).with_for_update().options(selectinload(User.roles)))
    if user is None or user.user_type != "ADMIN":
        raise NotFound("Admin user not found")
    normalized_codes = set(role_codes)
    if len(normalized_codes) != len(role_codes):
        raise Conflict("Role codes must not contain duplicates")
    roles = list(db.scalars(select(Role).where(Role.code.in_(normalized_codes))).all())
    if len(roles) != len(normalized_codes):
        raise Conflict("One or more role codes are unknown")
    if any(role.user_type != "ADMIN" for role in roles):
        raise Conflict("Admin users can only be assigned admin roles")

    before_codes = sorted(role.code for role in user.roles)
    after_codes = sorted(role.code for role in roles)
    if actor.id == user.id and "SUPER_ADMIN" not in after_codes:
        raise Conflict("You cannot remove your own Super Admin access")
    if "SUPER_ADMIN" in before_codes and "SUPER_ADMIN" not in after_codes and user.is_active:
        remaining_active = (
            db.scalar(
                select(func.count())
                .select_from(user_roles.join(User, user_roles.c.user_id == User.id))
                .where(
                    user_roles.c.role_id == super_admin_role.id,
                    User.is_active.is_(True),
                    User.id != user.id,
                )
            )
            or 0
        )
        if remaining_active == 0:
            raise Conflict("At least one active Super Admin must remain")

    user.roles = roles
    db.flush()
    audit.record(
        db,
        action="access.admin_user_roles_updated",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=actor.id,
        before={"role_codes": before_codes},
        after={"role_codes": after_codes},
        ctx=ctx,
    )
    db.commit()
    return AdminUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role_codes=after_codes,
    )
