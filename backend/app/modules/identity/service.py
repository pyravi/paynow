from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.errors import Conflict, TooManyAttempts, Unauthorized
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.core.time import utcnow
from app.modules.audit import service as audit
from app.modules.identity import repository as repo
from app.modules.identity.models import User, UserSession

# Used to keep response time similar when the email does not exist.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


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
    """Create a user inside the caller's transaction. Raises IntegrityError on duplicate email."""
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


def login(db: Session, *, email: str, password: str, ctx: RequestContext) -> tuple[User, str, UserSession]:
    settings = get_settings()
    email = email.strip().lower()
    now = utcnow()

    since = now - timedelta(minutes=settings.lockout_minutes)
    last_ok = repo.last_success_at(db, email)
    if last_ok and last_ok > since:
        since = last_ok
    if repo.count_failures_since(db, email, since) >= settings.max_failed_logins:
        raise TooManyAttempts("Too many failed attempts. Try again later.")

    user = repo.get_user_by_email(db, email)
    if user is None:
        verify_password(_DUMMY_HASH, password)
    valid = bool(user and user.is_active and verify_password(user.password_hash, password))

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
    token = new_session_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
        ip=ctx.ip,
        user_agent=(ctx.user_agent or "")[:255] or None,
    )
    repo.add_session(db, session)
    repo.add_login_attempt(db, email=email, user_id=user.id, success=True, ip=ctx.ip)
    user.last_login_at = now
    audit.record(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ctx=ctx,
    )
    db.commit()
    return user, token, session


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


__all__ = ["Conflict", "create_user", "login", "authenticate", "logout", "permissions_of"]
