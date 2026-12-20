from fastapi import APIRouter, Response

from app.api.deps import CtxDep, DbDep, Principal, PrincipalDep, build_principal
from app.core.config import get_settings
from app.modules.identity import service as identity
from app.modules.identity.schemas import (
    CaptchaConfig,
    LoginIn,
    LoginResult,
    MeOut,
    OtpIssuedOut,
    OtpRequestIn,
    OtpVerifyIn,
    PublicConfig,
)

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


def _result(outcome: identity.LoginOutcome, response: Response, db: DbDep) -> LoginResult:
    assert outcome.user and outcome.session and outcome.token
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        outcome.token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return LoginResult(status="ok", user=_me(build_principal(db, outcome.user, outcome.session)))


@router.get("/config", response_model=PublicConfig)
def public_config() -> PublicConfig:
    s = get_settings()
    return PublicConfig(
        otp_login_enabled=s.otp_login_enabled,
        otp_dev_echo=s.otp_dev_echo and not s.is_production,
        captcha=CaptchaConfig(provider=s.captcha_provider, site_key=s.captcha_site_key),
    )


@router.post("/login", response_model=LoginResult)
def login(body: LoginIn, response: Response, db: DbDep, ctx: CtxDep) -> LoginResult:
    outcome = identity.login(db, email=body.email, password=body.password, captcha_token=body.captcha_token, ctx=ctx)
    return _result(outcome, response, db)


@router.post("/otp/request", response_model=OtpIssuedOut)
def otp_request(body: OtpRequestIn, db: DbDep, ctx: CtxDep) -> OtpIssuedOut:
    issued = identity.request_otp(db, mobile=body.mobile, captcha_token=body.captcha_token, ctx=ctx)
    return OtpIssuedOut(
        challenge_id=issued.challenge_id,
        expires_in=issued.expires_in,
        resend_after=issued.resend_after,
        dev_otp=issued.dev_otp,
    )


@router.post("/otp/verify", response_model=LoginResult)
def otp_verify(body: OtpVerifyIn, response: Response, db: DbDep, ctx: CtxDep) -> LoginResult:
    return _result(identity.verify_otp(db, challenge_id=body.challenge_id, code=body.code, ctx=ctx), response, db)


@router.post("/logout", status_code=204)
def logout(response: Response, principal: PrincipalDep, db: DbDep, ctx: CtxDep) -> None:
    identity.logout(db, user=principal.user, session=principal.session, ctx=ctx)
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=MeOut)
def me(principal: PrincipalDep) -> MeOut:
    return _me(principal)


__all__ = ["router"]
