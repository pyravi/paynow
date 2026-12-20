import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class KycCase(TimestampMixin, Base):
    __tablename__ = "kyc_cases"
    __table_args__ = (
        CheckConstraint("status IN ('DRAFT','PENDING','APPROVED','REJECTED')", name="status_valid"),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_kyc_cases_merchant_status", "merchant_id", "status"),
        Index("uq_kyc_cases_merchant_version", "merchant_id", "version", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="DRAFT")
    pan_encrypted: Mapped[str] = mapped_column(String(255), nullable=False)
    pan_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    consent_version: Mapped[str | None] = mapped_column(String(40))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_ip: Mapped[str | None] = mapped_column(String(45))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_reason: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)


class KycEvidence(Base):
    __tablename__ = "kyc_evidence"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('PAN_CARD','BUSINESS_PROOF','ADDRESS_PROOF')",
            name="document_type_valid",
        ),
        CheckConstraint("size_bytes > 0 AND size_bytes <= 10485760", name="size_valid"),
        Index("ix_kyc_evidence_case", "case_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("kyc_cases.id", ondelete="CASCADE"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(20), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
