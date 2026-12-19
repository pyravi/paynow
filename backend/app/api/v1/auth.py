from fastapi import APIRouter, Response

from app.api.deps import CtxDep, DbDep, Principal, PrincipalDep, build_principal
from app.core.config import get_settings
from app.modules.identity import service as identity
from app.modules.identity.schemas import LoginIn, MeOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _me(p: Principal) -> MeOut:
    return MeOut(
        id=p.user.id,
        email=p.user.email,
        full_name=p.user.full_name,
        user_type=p.user.user_type,
        roles=p.roles,
        permissions=sorted(p.permissions),
        merchant_id=p.merchant_id,
    )


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, response: Response, db: DbDep, ctx: CtxDep) -> MeOut:
    settings = get_settings()
    user, token, session = identity.login(db, email=body.email, password=body.password, ctx=ctx)
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return _me(build_principal(db, user, session))


@router.post("/logout", status_code=204)
def logout(response: Response, principal: PrincipalDep, db: DbDep, ctx: CtxDep) -> None:
    identity.logout(db, user=principal.user, session=principal.session, ctx=ctx)
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=MeOut)
def me(principal: PrincipalDep) -> MeOut:
    return _me(principal)
