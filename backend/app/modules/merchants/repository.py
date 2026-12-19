import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.merchants.models import Merchant, MerchantUser, merchant_code_seq


def next_code(db: Session) -> str:
    return f"MRC{db.scalar(merchant_code_seq.next_value())}"


def get(db: Session, merchant_id: uuid.UUID) -> Merchant | None:
    return db.get(Merchant, merchant_id)


def get_membership(db: Session, user_id: uuid.UUID) -> MerchantUser | None:
    return db.scalar(select(MerchantUser).where(MerchantUser.user_id == user_id))


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(db: Session, *, q: str | None, status: str | None, page: int, page_size: int) -> tuple[list[Merchant], int]:
    stmt = select(Merchant)
    if status:
        stmt = stmt.where(Merchant.status == status)
    if q and q.strip():
        like = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                Merchant.code.ilike(like, escape="\\"),
                Merchant.legal_name.ilike(like, escape="\\"),
                Merchant.trade_name.ilike(like, escape="\\"),
                Merchant.email.ilike(like, escape="\\"),
                Merchant.mobile.ilike(like, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Merchant.created_at.desc(), Merchant.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(rows), total


def count_by_status(db: Session) -> dict[str, int]:
    rows = db.execute(select(Merchant.status, func.count()).group_by(Merchant.status)).all()
    return {status: count for status, count in rows}
