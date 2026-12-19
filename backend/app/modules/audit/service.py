import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import RequestContext
from app.modules.audit.models import AuditLog


def record(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_type: str | None = None,
    merchant_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
    ctx: RequestContext | None = None,
) -> AuditLog:
    """Add an audit row in the caller's transaction (no commit here).

    Never pass secrets, OTPs, full PAN or bank account numbers in before/after/meta.
    """
    entry = AuditLog(
        actor_type=actor_type or ("USER" if actor_user_id else "ANONYMOUS"),
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        merchant_id=merchant_id,
        before=before,
        after=after,
        meta=meta,
        ip=ctx.ip if ctx else None,
        request_id=ctx.request_id if ctx else None,
    )
    db.add(entry)
    db.flush()
    return entry


def list_logs(
    db: Session,
    *,
    entity_type: str | None,
    action: str | None,
    merchant_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if merchant_id:
        stmt = stmt.where(AuditLog.merchant_id == merchant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AuditLog.occurred_at.desc(), AuditLog.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total
