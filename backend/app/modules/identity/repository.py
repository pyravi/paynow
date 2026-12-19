import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.identity.models import LoginAttempt, Role, User, UserSession


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def get_roles_by_code(db: Session, codes: list[str]) -> list[Role]:
    return list(db.scalars(select(Role).where(Role.code.in_(codes))).all())


def add_login_attempt(db: Session, *, email: str, user_id: uuid.UUID | None, success: bool, ip: str | None) -> None:
    db.add(LoginAttempt(email=email, user_id=user_id, success=success, ip=ip))
    db.flush()


def last_success_at(db: Session, email: str) -> datetime | None:
    return db.scalar(
        select(func.max(LoginAttempt.created_at)).where(LoginAttempt.email == email, LoginAttempt.success.is_(True))
    )


def count_failures_since(db: Session, email: str, since: datetime) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.email == email,
                LoginAttempt.success.is_(False),
                LoginAttempt.created_at > since,
            )
        )
        or 0
    )


def add_session(db: Session, session: UserSession) -> None:
    db.add(session)
    db.flush()


def get_session_by_hash(db: Session, token_hash: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
