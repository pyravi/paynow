import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class CommissionRateIn(BaseModel):
    rate_bps: int = Field(ge=0, le=10_000)


class CommissionRateOut(BaseModel):
    biller_code: str
    biller_name: str
    rate_bps: int
    updated_by: uuid.UUID | None
    updated_at: datetime | None


class CommissionPage(BaseModel):
    items: list[CommissionRateOut]


class CommissionRecordOut(BaseModel):
    payment_id: uuid.UUID
    biller_code: str
    biller_name: str
    amount_paise: int
    commission_bps: int
    commission_paise: int
    created_at: datetime


class CommissionRecordPage(BaseModel):
    items: list[CommissionRecordOut]
    total: int
    page: int
    page_size: int


CommissionBillerCode = Annotated[str, StringConstraints(min_length=1, max_length=40)]
