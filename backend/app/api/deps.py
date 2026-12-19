import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import Forbidden, Unauthorized
from app.db.session import SessionLocal
from app.modules.identity import service as identity
from app.modules.identity.models import User, UserSession
from app.modules.merchants import service as merchants

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "bbps-web"


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


DbDep = Annotated[Session, Depends(get_db)]


def get_request_ctx(request: Request) -> RequestContext:
    return RequestContext(
        ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        user_agent=request.headers.get("user-agent"),
    )


CtxDep = Annotated[RequestContext, Depends(get_request_ctx)]


@dataclass
class Principal:
    user: User
    session: UserSession
    permissions: set[str]
    roles: list[str]
    merchant_id: uuid.UUID | None

    @property
    def is_admin(self) -> bool:
        return self.user.user_type == "ADMIN"


def build_principal(db: Session, user: User, session: UserSession) -> Principal:
    merchant_id = merchants.membership_merchant_id(db, user.id) if user.user_type == "MERCHANT" else None
    return Principal(
        user=user,
        session=session,
        permissions=identity.permissions_of(user),
        roles=sorted(r.code for r in user.roles),
        merchant_id=merchant_id,
    )


def get_current_principal(request: Request, db: DbDep) -> Principal:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    from_cookie = token is not None
    if token is None:
        header = request.headers.get("authorization", "")
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
    if not token:
        raise Unauthorized("Authentication required")

    # Cookie-authenticated state-changing calls must carry our custom header (CSRF defence
    # in depth on top of SameSite=Lax). Bearer-token clients are not exposed to CSRF.
    if from_cookie and request.method not in SAFE_METHODS:
        if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
            raise Forbidden("Missing CSRF header")

    auth = identity.authenticate(db, token)
    if auth is None:
        raise Unauthorized("Session expired or invalid")
    user, session = auth
    return build_principal(db, user, session)


PrincipalDep = Annotated[Principal, Depends(get_current_principal)]


def require_permissions(*codes: str) -> Callable[[Principal], Principal]:
    needed = set(codes)

    def dependency(principal: PrincipalDep) -> Principal:
        if not needed <= principal.permissions:
            raise Forbidden("You do not have permission to perform this action")
        return principal

    return dependency


def require_merchant_user(principal: PrincipalDep) -> Principal:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal
