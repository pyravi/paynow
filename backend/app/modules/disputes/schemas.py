import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class RefundRequestIn(BaseModel):
    reason: Reason


class RefundReviewIn(BaseModel):
    reason: Reason


class RefundOut(BaseModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    merchant_id: uuid.UUID
    status: Literal["PENDING", "PROCESSING", "UNKNOWN", "APPROVED", "REJECTED", "FAILED"]
    reason: str
    ledger_transaction_id: uuid.UUID | None
    created_at: datetime
    reviewed_at: datetime | None


class RefundPage(BaseModel):
    items: list[RefundOut]
    total: int
    page: int
    page_size: int


class DisputeIn(BaseModel):
    payment_id: uuid.UUID
    reason: Reason


class DisputeReviewIn(BaseModel):
    decision: Literal["RESOLVED", "REJECTED"]
    note: Reason


class DisputeOut(BaseModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    merchant_id: uuid.UUID
    status: Literal["OPEN", "RESOLVED", "REJECTED"]
    reason: str
    resolution_note: str | None
    created_at: datetime
    reviewed_at: datetime | None


class DisputePage(BaseModel):
    items: list[DisputeOut]
    total: int
    page: int
    page_size: int
