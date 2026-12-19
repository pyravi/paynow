import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Sequence, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

merchant_code_seq = Sequence("merchant_code_seq", start=100001, metadata=Base.metadata)

MERCHANT_STATUSES = ("PENDING", "ACTIVE", "SUSPENDED", "CLOSED")


class Merchant(TimestampMixin, Base):
    __tablename__ = "merchants"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','ACTIVE','SUSPENDED','CLOSED')", name="status_valid"),
        Index("uq_merchants_email_lower", text("lower(email)"), unique=True),
        Index("ix_merchants_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    trade_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))
    mobile: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(20), server_default="PENDING", default="PENDING")
    status_reason: Mapped[str | None] = mapped_column(String(500))
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))

    profile: Mapped["MerchantProfile | None"] = relationship(
        back_populates="merchant", uselist=False, lazy="selectin", cascade="all, delete-orphan"
    )


class MerchantProfile(TimestampMixin, Base):
    __tablename__ = "merchant_profiles"

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("merchants.id", ondelete="CASCADE"), primary_key=True
    )
    contact_person: Mapped[str | None] = mapped_column(String(200))
    address_line1: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    pincode: Mapped[str | None] = mapped_column(String(6))

    merchant: Mapped[Merchant] = relationship(back_populates="profile")


class MerchantUser(Base):
    """Links a merchant-type user to exactly one merchant (tenant)."""

    __tablename__ = "merchant_users"
    __table_args__ = (CheckConstraint("member_role IN ('OWNER','STAFF')", name="member_role_valid"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("merchants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    member_role: Mapped[str] = mapped_column(String(10), default="OWNER")
