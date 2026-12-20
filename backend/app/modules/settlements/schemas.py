import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


class SettlementRequestIn(BaseModel):
    amount_paise: int = Field(gt=0, le=10**13)
    idempotency_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class SettlementReviewIn(BaseModel):
    bank_utr: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=6, max_length=35, pattern=r"^[A-Za-z0-9][A-Za-z0-9/-]*$"),
    ]


class SettlementRejectIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class SettlementOut(BaseModel):
    id: uuid.UUID
    amount_paise: int
    status: Literal["PENDING", "SETTLED", "REJECTED"]
    bank_utr: str | None
    ledger_transaction_id: uuid.UUID | None
    requested_by: uuid.UUID
    reviewed_by: uuid.UUID | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


class SettlementPage(BaseModel):
    items: list[SettlementOut]
    total: int
    page: int
    page_size: int
