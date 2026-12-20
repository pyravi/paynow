"""Read-only queries for the ledger APIs."""

import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import Conflict
from app.modules.ledger.models import (
    CREDIT_NORMAL,
    LedgerAccount,
    LedgerBalance,
    LedgerEntry,
    LedgerTransaction,
)
from app.modules.ledger.schemas import (
    AccountOut,
    BalanceOut,
    EntryOut,
    IntegrityOut,
    StatementRow,
    TransactionOut,
)
from app.modules.merchants.models import Merchant


def _like(value: str) -> str:
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def merchant_balance(db: Session, merchant_id: uuid.UUID) -> tuple[uuid.UUID | None, BalanceOut]:
    row = db.execute(
        select(LedgerAccount.id, LedgerBalance.posted_paise, LedgerBalance.reserved_paise)
        .join(LedgerBalance, LedgerBalance.account_id == LedgerAccount.id)
        .where(LedgerAccount.merchant_id == merchant_id)
    ).first()
    if row is None:
        return None, BalanceOut(posted_paise=0, reserved_paise=0, available_paise=0)
    return row[0], BalanceOut(posted_paise=row[1], reserved_paise=row[2], available_paise=row[1] - row[2])


MAX_STATEMENT_EXPORT_ROWS = 10_000


def _statement_conditions(
    account_id: uuid.UUID,
    start_date: date | None,
    end_date: date | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [LedgerEntry.account_id == account_id]
    if start_date is not None:
        conditions.append(LedgerEntry.posted_at >= datetime.combine(start_date, time.min, tzinfo=UTC))
    if end_date is not None:
        conditions.append(LedgerEntry.posted_at < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC))
    return conditions


def statement(
    db: Session,
    account_id: uuid.UUID,
    page: int,
    page_size: int,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[list[StatementRow], int]:
    conditions = _statement_conditions(account_id, start_date, end_date)
    base = (
        select(LedgerEntry, LedgerTransaction)
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .where(*conditions)
    )
    total = db.scalar(select(func.count()).select_from(LedgerEntry).where(*conditions)) or 0
    rows = db.execute(base.order_by(LedgerEntry.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [
        StatementRow(
            entry_id=e.id,
            transaction_id=t.id,
            posted_at=e.posted_at,
            kind=t.kind,
            description=t.description,
            reference_type=t.reference_type,
            reference_id=t.reference_id,
            direction=e.direction,
            amount_paise=e.amount_paise,
            balance_after_paise=e.balance_after_paise,
        )
        for e, t in rows
    ]
    return items, total


def statement_export(
    db: Session,
    account_id: uuid.UUID,
    start_date: date | None,
    end_date: date | None,
) -> list[StatementRow]:
    items, total = statement(
        db,
        account_id,
        1,
        MAX_STATEMENT_EXPORT_ROWS + 1,
        start_date,
        end_date,
    )
    if total > MAX_STATEMENT_EXPORT_ROWS:
        raise Conflict(f"Statement export is limited to {MAX_STATEMENT_EXPORT_ROWS} rows; narrow the date range")
    return items


def list_accounts(
    db: Session, *, q: str | None, owner_type: str | None, page: int, page_size: int
) -> tuple[list[AccountOut], int]:
    stmt = (
        select(LedgerAccount, LedgerBalance, Merchant.code)
        .join(LedgerBalance, LedgerBalance.account_id == LedgerAccount.id)
        .outerjoin(Merchant, Merchant.id == LedgerAccount.merchant_id)
    )
    if owner_type:
        stmt = stmt.where(LedgerAccount.owner_type == owner_type)
    if q and q.strip():
        like = _like(q.strip())
        stmt = stmt.where(LedgerAccount.code.ilike(like, escape="\\") | Merchant.code.ilike(like, escape="\\"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(LedgerAccount.owner_type.desc(), LedgerAccount.code)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        AccountOut(
            id=a.id,
            code=a.code,
            name=a.name,
            account_type=a.account_type,
            owner_type=a.owner_type,
            merchant_id=a.merchant_id,
            merchant_code=mcode,
            allow_negative=a.allow_negative,
            posted_paise=b.posted_paise,
            reserved_paise=b.reserved_paise,
            available_paise=b.posted_paise - b.reserved_paise,
        )
        for a, b, mcode in rows
    ]
    return items, total


def _with_entries(db: Session, txns: list[LedgerTransaction]) -> list[TransactionOut]:
    ids = [t.id for t in txns]
    entries = db.execute(
        select(LedgerEntry, LedgerAccount.code, LedgerAccount.name)
        .join(LedgerAccount, LedgerAccount.id == LedgerEntry.account_id)
        .where(LedgerEntry.transaction_id.in_(ids))
        .order_by(LedgerEntry.id)
    ).all()
    by_txn: dict[uuid.UUID, list[EntryOut]] = {t.id: [] for t in txns}
    for e, code, name in entries:
        by_txn[e.transaction_id].append(
            EntryOut(
                id=e.id,
                account_id=e.account_id,
                account_code=code,
                account_name=name,
                direction=e.direction,
                amount_paise=e.amount_paise,
                balance_after_paise=e.balance_after_paise,
            )
        )
    return [
        TransactionOut(
            id=t.id,
            kind=t.kind,
            description=t.description,
            reference_type=t.reference_type,
            reference_id=t.reference_id,
            posted_at=t.posted_at,
            reverses_transaction_id=t.reverses_transaction_id,
            entries=by_txn[t.id],
        )
        for t in txns
    ]


def list_transactions(
    db: Session, *, account_id: uuid.UUID | None, kind: str | None, page: int, page_size: int
) -> tuple[list[TransactionOut], int]:
    stmt = select(LedgerTransaction)
    if account_id:
        stmt = stmt.where(
            LedgerTransaction.id.in_(select(LedgerEntry.transaction_id).where(LedgerEntry.account_id == account_id))
        )
    if kind:
        stmt = stmt.where(LedgerTransaction.kind == kind)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    txns = list(
        db.scalars(
            stmt.order_by(LedgerTransaction.posted_at.desc(), LedgerTransaction.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return (_with_entries(db, txns) if txns else []), total


def get_transaction(db: Session, transaction_id: uuid.UUID) -> TransactionOut | None:
    txn = db.get(LedgerTransaction, transaction_id)
    return _with_entries(db, [txn])[0] if txn else None


def integrity(db: Session) -> IntegrityOut:
    """Re-derive everything from the immutable entries and compare with the stored balances."""
    debits, credits, entries = db.execute(
        select(
            func.coalesce(func.sum(case((LedgerEntry.direction == "DEBIT", LedgerEntry.amount_paise), else_=0)), 0),
            func.coalesce(func.sum(case((LedgerEntry.direction == "CREDIT", LedgerEntry.amount_paise), else_=0)), 0),
            func.count(),
        )
    ).one()
    txns = db.scalar(select(func.count()).select_from(LedgerTransaction)) or 0

    credit_normal = list(CREDIT_NORMAL)
    normal_side = case((LedgerAccount.account_type.in_(credit_normal), "CREDIT"), else_="DEBIT")
    derived = func.coalesce(
        func.sum(
            case((LedgerEntry.direction == normal_side, LedgerEntry.amount_paise), else_=-LedgerEntry.amount_paise)
        ),
        0,
    )
    rows = db.execute(
        select(LedgerAccount.id, LedgerBalance.posted_paise, derived)
        .join(LedgerBalance, LedgerBalance.account_id == LedgerAccount.id)
        .outerjoin(LedgerEntry, LedgerEntry.account_id == LedgerAccount.id)
        .group_by(LedgerAccount.id, LedgerBalance.posted_paise)
    ).all()
    mismatches = sum(1 for _id, stored, recomputed in rows if stored != recomputed)
    return IntegrityOut(
        transactions=txns,
        entries=entries,
        total_debits_paise=int(debits),
        total_credits_paise=int(credits),
        balanced=int(debits) == int(credits),
        accounts_checked=len(rows),
        projection_mismatches=mismatches,
    )
