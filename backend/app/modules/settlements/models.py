import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProviderSettlement(Base):
    __tablename__ = "provider_settlements"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("status IN ('PENDING','SETTLED','REJECTED')", name="status_valid"),
        CheckConstraint(
            "status != 'SETTLED' OR (bank_utr IS NOT NULL AND ledger_transaction_id IS NOT NULL "
            "AND reviewed_by IS NOT NULL)",
            name="settled_evidence_required",
        ),
        Index("ix_provider_settlements_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="PENDING")
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    bank_utr: Mapped[str | None] = mapped_column(String(35), unique=True)
    ledger_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("ledger_transactions.id"), unique=True
    )
    review_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
