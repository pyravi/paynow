import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.crypto import code_digest, digests_equal
from app.core.errors import NotFound, TooManyAttempts, Unauthorized
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity import captcha
from app.modules.identity import repository as repo
from app.modules.identity.models import AuthChallenge, User, UserSession
from app.modules.identity.sms import get_sms_sender

# Used to keep response time similar when the email does not exist.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")
_BAD_CODE = "Invalid or expired code"


@dataclass
class LoginOutcome:
    user: User | None = None
    session: UserSession | None = None
    token: str | None = None


def permissions_of(user: User) -> set[str]:
    return {p.code for role in user.roles for p in role.permissions}


def create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    mobile: str | None,
    password: str,
    user_type: str,
    role_codes: list[str],
) -> User:
    """Create a user inside the caller's transaction. Raises IntegrityError on duplicate email or mobile."""
    user = User(
        email=email.strip(),
        full_name=full_name.strip(),
        mobile=mobile,
        password_hash=hash_password(password),
        user_type=user_type,
        roles=repo.get_roles_by_code(db, role_codes),
    )
    db.add(user)
    db.flush()
    return user


# ---- shared pieces ---------------------------------------------------------------------------


def _check_lockout(db: Session, email: str) -> None:
    settings = get_settings()
    since = utcnow() - timedelta(minutes=settings.lockout_minutes)
    last_ok = repo.last_success_at(db, email)
    if last_ok and last_ok > since:
        since = last_ok
    if repo.count_failures_since(db, email, since) >= settings.max_failed_logins:
        raise TooManyAttempts("Too many failed attempts. Try again later.")


def _record_failure(db: Session, user: User, ctx: RequestContext, action: str) -> None:
    repo.add_login_attempt(db, email=user.email.lower(), user_id=user.id, success=False, ip=ctx.ip)
    audit.record(db, action=action, entity_type="user", entity_id=user.id, actor_user_id=user.id, ctx=ctx)


def _finalize(db: Session, user: User, ctx: RequestContext, method: str) -> LoginOutcome:
    """Create the session. Only called once every required step has passed."""
    settings = get_settings()
    now = utcnow()
    token = new_session_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
        ip=ctx.ip,
        user_agent=(ctx.user_agent or "")[:255] or None,
    )
    repo.add_session(db, session)
    repo.add_login_attempt(db, email=user.email.lower(), user_id=user.id, success=True, ip=ctx.ip)
    user.last_login_at = now
    audit.record(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        meta={"method": method},
        ctx=ctx,
    )
    db.commit()
    return LoginOutcome(user=user, session=session, token=token)


# ---- password sign-in ------------------------------------------------------------------------


def login(db: Session, *, email: str, password: str, captcha_token: str | None, ctx: RequestContext) -> LoginOutcome:
    captcha.verify(captcha_token, ctx.ip)
    email = email.strip().lower()
    _check_lockout(db, email)

    user = repo.get_user_by_email(db, email)
    if user is None:
        verify_password(_DUMMY_HASH, password)
    valid = bool(
        user and user.is_active and user.user_type == "ADMIN" and verify_password(user.password_hash, password)
    )

    if not valid:
        repo.add_login_attempt(db, email=email, user_id=user.id if user else None, success=False, ip=ctx.ip)
        audit.record(
            db,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id if user else None,
            meta={"email": email},
            ctx=ctx,
        )
        db.commit()  # the failure itself must persist even though we raise
        raise Unauthorized("Invalid email or password")

    assert user is not None
    return _finalize(db, user, ctx, method="password")


# ---- mobile OTP sign-in (merchant users) -----------------------------------------------------


@dataclass
class OtpIssued:
    challenge_id: uuid.UUID
    expires_in: int
    resend_after: int
    dev_otp: str | None


def request_otp(db: Session, *, mobile: str, captcha_token: str | None, ctx: RequestContext) -> OtpIssued:
    settings = get_settings()
    if not settings.otp_login_enabled:
        raise NotFound("OTP sign-in is not enabled")
    captcha.verify(captcha_token, ctx.ip)

    now = utcnow()
    last = repo.last_challenge_at(db, kind="OTP_LOGIN", mobile=mobile)
    if last and (now - last).total_seconds() < settings.otp_resend_cooldown_seconds:
        wait = int(settings.otp_resend_cooldown_seconds - (now - last).total_seconds()) + 1
        raise TooManyAttempts(f"Please wait {wait} seconds before requesting another code")
    hour_ago = now - timedelta(hours=1)
    if (
        repo.count_challenges_since(db, kind="OTP_LOGIN", since=hour_ago, mobile=mobile)
        >= settings.otp_max_sends_per_hour
    ):
        raise TooManyAttempts("Too many codes requested. Try again later.")
    if (
        ctx.ip
        and repo.count_challenges_since(db, kind="OTP_LOGIN", since=hour_ago, ip=ctx.ip)
        >= settings.otp_max_sends_per_ip_hour
    ):
        raise TooManyAttempts("Too many codes requested. Try again later.")

    # Same behaviour whether or not the mobile belongs to a user: a challenge is always created,
    # but a code is only sent to an eligible merchant user.
    user = repo.get_user_by_mobile(db, mobile)
    eligible = bool(user and user.is_active and user.user_type == "MERCHANT")
    code = "".join(str(secrets.randbelow(10)) for _ in range(settings.otp_length))
    ch = AuthChallenge(
        kind="OTP_LOGIN",
        user_id=user.id if (user and eligible) else None,
        mobile=mobile,
        ip=ctx.ip,
        expires_at=now + timedelta(seconds=settings.otp_ttl_seconds),
    )
    db.add(ch)
    db.flush()
    ch.code_hash = code_digest(f"otp:{ch.id}", code)
    audit.record(
        db,
        action="auth.otp_requested",
        entity_type="user",
        entity_id=user.id if (user and eligible) else None,
        meta={"mobile_last4": mobile[-4:], "sent": eligible},
        ctx=ctx,
    )
    db.commit()
    if eligible:
        minutes = max(1, settings.otp_ttl_seconds // 60)
        get_sms_sender().send(
            mobile, f"{code} is your BBPS Platform sign-in code. Valid for {minutes} minutes. Do not share it."
        )
    return OtpIssued(
        challenge_id=ch.id,
        expires_in=settings.otp_ttl_seconds,
        resend_after=settings.otp_resend_cooldown_seconds,
        dev_otp=code if (eligible and settings.otp_dev_echo) else None,
    )


def verify_otp(db: Session, *, challenge_id: uuid.UUID, code: str, ctx: RequestContext) -> LoginOutcome:
    settings = get_settings()
    if not settings.otp_login_enabled:
        raise NotFound("OTP sign-in is not enabled")
    ch = repo.get_challenge_for_update(db, challenge_id)
    if (
        ch is None
        or ch.kind != "OTP_LOGIN"
        or ch.consumed_at is not None
        or ch.expires_at <= utcnow()
        or ch.attempts >= settings.otp_max_attempts
    ):
        raise Unauthorized(_BAD_CODE)
    ch.attempts += 1
    db.flush()
    user = repo.get_user(db, ch.user_id) if ch.user_id else None
    matches = digests_equal(code_digest(f"otp:{ch.id}", code.strip()), ch.code_hash or "")
    if not (matches and user and user.is_active and user.user_type == "MERCHANT"):
        audit.record(
            db,
            action="auth.otp_failed",
            entity_type="user",
            entity_id=ch.user_id,
            meta={"attempt": ch.attempts},
            ctx=ctx,
        )
        db.commit()
        raise Unauthorized(_BAD_CODE)
    ch.consumed_at = utcnow()
    return _finalize(db, user, ctx, method="otp")


# ---- session ---------------------------------------------------------------------------------


def authenticate(db: Session, token: str) -> tuple[User, UserSession] | None:
    session = repo.get_session_by_hash(db, hash_token(token))
    if session is None or session.revoked_at is not None or session.expires_at <= utcnow():
        return None
    user = repo.get_user(db, session.user_id)
    if user is None or not user.is_active:
        return None
    return user, session


def logout(db: Session, *, user: User, session: UserSession, ctx: RequestContext) -> None:
    session.revoked_at = utcnow()
    audit.record(
        db,
        action="auth.logout",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ctx=ctx,
    )
    db.commit()
