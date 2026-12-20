import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

AccountNumber = Annotated[str, StringConstraints(pattern=r"^\d{9,18}$")]
Ifsc = Annotated[str, StringConstraints(pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")]
Utr = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9/-]{5,34}$")]


class PayoutRequestIn(BaseModel):
    amount_rupees: Decimal = Field(gt=0, max_digits=14, decimal_places=2, le=Decimal("100000000000.00"))
    beneficiary_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    account_number: AccountNumber
    ifsc: Ifsc
    idempotency_key: Annotated[str, StringConstraints(min_length=1, max_length=100)]

    @field_validator("account_number", mode="before")
    @classmethod
    def normalize_account_number(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("ifsc", mode="before")
    @classmethod
    def normalize_ifsc(cls, value: str) -> str:
        return value.strip().upper() if isinstance(value, str) else value


class PayoutOut(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_code: str
    merchant_name: str
    amount_paise: int
    beneficiary_name: str
    account_last4: str
    ifsc: str
    status: Literal["PENDING", "APPROVED", "PAID", "REJECTED"]
    bank_utr: str | None
    approved_at: datetime | None
    paid_at: datetime | None
    reviewed_at: datetime | None
    review_reason: str | None
    created_at: datetime


class PayoutPage(BaseModel):
    items: list[PayoutOut]
    total: int
    page: int
    page_size: int


class PayoutReviewIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class PayoutConfirmIn(BaseModel):
    bank_utr: Utr

    @field_validator("bank_utr", mode="before")
    @classmethod
    def normalize_utr(cls, value: str) -> str:
        return value.strip().upper() if isinstance(value, str) else value


class BeneficiaryOut(BaseModel):
    beneficiary_name: str
    account_number: str
    ifsc: str
