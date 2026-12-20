"""Double-entry ledger tables. All amounts are integer paise (BIGINT); no floats anywhere.

Immutability and balance rules are enforced in PostgreSQL itself (see the Sprint 3 migration):
  * ledger_transactions and ledger_entries reject UPDATE and DELETE;
  * every transaction must have equal debits and credits (deferred constraint trigger);
  * ledger_balances can never make `posted - reserved` negative for accounts that forbid it.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ACCOUNT_TYPES = ("ASSET", "LIABILITY", "INCOME", "EXPENSE", "EQUITY")
CREDIT_NORMAL = {"LIABILITY", "INCOME", "EQUITY"}


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"
    __table_args__ = (
        CheckConstraint("account_type IN ('ASSET','LIABILITY','INCOME','EXPENSE','EQUITY')", name="account_type_valid"),
        CheckConstraint("owner_type IN ('SYSTEM','MERCHANT')", name="owner_type_valid"),
        CheckConstraint("(owner_type = 'MERCHANT') = (merchant_id IS NOT NULL)", name="merchant_owner_consistent"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    account_type: Mapped[str] = mapped_column(String(12))
    owner_type: Mapped[str] = mapped_column(String(10))
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("merchants.id"), unique=True)
    currency: Mapped[str] = mapped_column(String(3), server_default="INR", default="INR")
    allow_negative: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LedgerBalance(Base):
    """Transactionally maintained projection of the entries (never edited outside the ledger service).

    posted_paise is on the account's normal side (credits - debits for liability/income/equity accounts,
    debits - credits for asset/expense accounts). available = posted - reserved.
    """

    __tablename__ = "ledger_balances"
    __table_args__ = (CheckConstraint("reserved_paise >= 0", name="reserved_non_negative"),)

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_accounts.id"), primary_key=True)
    posted_paise: Mapped[int] = mapped_column(BigInteger, server_default="0", default=0)
    reserved_paise: Mapped[int] = mapped_column(BigInteger, server_default="0", default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"
    __table_args__ = (Index("ix_ledger_transactions_reference", "reference_type", "reference_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(40))
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    reference_type: Mapped[str | None] = mapped_column(String(40))
    reference_id: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(255), server_default="", default="")
    reverses_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("ledger_transactions.id"), unique=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("direction IN ('DEBIT','CREDIT')", name="direction_valid"),
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        Index("ix_ledger_entries_account", "account_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    transaction_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_transactions.id"), index=True)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_accounts.id"))
    direction: Mapped[str] = mapped_column(String(6))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    balance_after_paise: Mapped[int] = mapped_column(BigInteger)  # account's posted balance right after this line
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LedgerHold(Base):
    """A reservation of available balance (for example while a bill payment is in flight)."""

    __tablename__ = "ledger_holds"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("status IN ('ACTIVE','COMMITTED','RELEASED')", name="status_valid"),
        Index("ix_ledger_holds_account_status", "account_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_accounts.id"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(10), server_default="ACTIVE", default="ACTIVE")
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    reference_type: Mapped[str | None] = mapped_column(String(40))
    reference_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ledger_transactions.id"))
