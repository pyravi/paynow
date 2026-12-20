import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BillerAvailability(Base):
    __tablename__ = "biller_availability"

    biller_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ProviderRuntimeConfig(Base):
    __tablename__ = "provider_runtime_config"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton_id"),
        CheckConstraint("provider_mode IN ('mock','disabled')", name="provider_mode_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    provider_mode: Mapped[str] = mapped_column(String(10), nullable=False)
    updated_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class BillFetch(Base):
    __tablename__ = "bbps_bill_fetches"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        Index("ix_bbps_bill_fetches_merchant_created", "merchant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    biller_code: Mapped[str] = mapped_column(String(40), nullable=False)
    biller_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_reference_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    bill_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class BbpsPayment(Base):
    __tablename__ = "bbps_payments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','SUCCEEDED','FAILED','UNKNOWN','REFUND_PENDING','REFUNDED')",
            name="status_valid",
        ),
        CheckConstraint(
            "amount_paise > 0 AND commission_paise >= 0 AND commission_paise <= amount_paise", name="amounts_valid"
        ),
        CheckConstraint("commission_bps >= 0 AND commission_bps <= 10000", name="commission_bps_valid"),
        CheckConstraint(
            "status NOT IN ('SUCCEEDED','REFUND_PENDING','REFUNDED') OR ledger_transaction_id IS NOT NULL",
            name="ledger_transaction_required",
        ),
        Index("ix_bbps_payments_merchant_created", "merchant_id", "created_at"),
        Index("ix_bbps_payments_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bill_fetch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bbps_bill_fetches.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    initiated_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    biller_code: Mapped[str] = mapped_column(String(40), nullable=False)
    biller_name: Mapped[str] = mapped_column(String(120), nullable=False)
    bill_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    commission_bps: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    commission_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="PENDING")
    provider_reference: Mapped[str | None] = mapped_column(String(100), unique=True)
    provider_status: Mapped[str | None] = mapped_column(String(20))
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    hold_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_holds.id"), unique=True, nullable=False)
    ledger_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("ledger_transactions.id"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class BbpsWebhookEvent(Base):
    __tablename__ = "bbps_webhook_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    event_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bbps_payments.id", ondelete="RESTRICT"), nullable=False
    )
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
