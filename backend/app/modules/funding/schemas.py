import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

Utr = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9/-]{5,34}$")]


class FundingRequestIn(BaseModel):
    amount_rupees: Decimal = Field(gt=0, max_digits=14, decimal_places=2, le=Decimal("100000000000.00"))
    utr: Utr

    @field_validator("utr", mode="before")
    @classmethod
    def normalize_utr(cls, value: str) -> str:
        return value.strip().upper() if isinstance(value, str) else value


class FundingRequestOut(BaseModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    merchant_code: str
    merchant_name: str
    amount_paise: int
    utr: str
    status: Literal["PENDING", "MATCHED", "APPROVED", "REJECTED"]
    matched_at: datetime | None
    reviewed_at: datetime | None
    review_reason: str | None
    ledger_transaction_id: uuid.UUID | None
    evidence_filename: str | None = None
    evidence_content_type: str | None = None
    evidence_size_bytes: int | None = None
    evidence_uploaded_at: datetime | None = None
    created_at: datetime


class FundingRequestPage(BaseModel):
    items: list[FundingRequestOut]
    total: int
    page: int
    page_size: int


class StatementLineOut(BaseModel):
    id: uuid.UUID
    import_id: uuid.UUID
    line_number: int
    transaction_date: date
    amount_paise: int
    utr: str
    description: str
    status: Literal["UNMATCHED", "MATCHED", "CREDITED", "REJECTED"]


class StatementLinePage(BaseModel):
    items: list[StatementLineOut]
    total: int
    page: int
    page_size: int


class FundingMatchIn(BaseModel):
    funding_request_id: uuid.UUID
    statement_line_id: uuid.UUID


class FundingReviewIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class StatementImportOut(BaseModel):
    id: uuid.UUID
    filename: str
    sha256: str
    line_count: int
    created_at: datetime
