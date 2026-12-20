import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class ReconciliationRunOut(BaseModel):
    id: uuid.UUID
    filename: str
    sha256: str
    line_count: int
    exception_count: int
    created_at: datetime


class ReconciliationRunPage(BaseModel):
    items: list[ReconciliationRunOut]
    total: int
    page: int
    page_size: int


class ReconciliationLineOut(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    payment_id: uuid.UUID | None
    provider_reference: str
    provider_status: str
    transaction_date: date
    amount_paise: int
    result: Literal["MATCHED", "LOCAL_MISSING", "STATUS_MISMATCH", "AMOUNT_MISMATCH", "UNKNOWN_REFERENCE"]
    detail: str


class ReconciliationLinePage(BaseModel):
    items: list[ReconciliationLineOut]
    total: int
    page: int
    page_size: int
