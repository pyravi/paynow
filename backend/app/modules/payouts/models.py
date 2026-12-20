import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class MerchantPayoutRequest(TimestampMixin, Base):
    __tablename__ = "merchant_payout_requests"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','APPROVED','PAID','REJECTED')", name="status_valid"),
        CheckConstraint("amount_paise > 0 AND amount_paise <= 10000000000000", name="amount_valid"),
        Index("ix_merchant_payout_requests_merchant_created", "merchant_id", "created_at"),
        Index("ix_merchant_payout_requests_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("merchants.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    beneficiary_name: Mapped[str] = mapped_column(String(200), nullable=False)
    account_number_encrypted: Mapped[str] = mapped_column(String(512), nullable=False)
    account_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    ifsc: Mapped[str] = mapped_column(String(11), nullable=False)
    hold_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ledger_holds.id"), unique=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="PENDING")
    bank_utr: Mapped[str | None] = mapped_column(String(35), unique=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_reason: Mapped[str | None] = mapped_column(String(500))
