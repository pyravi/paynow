import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

BillerCode = Annotated[str, StringConstraints(min_length=1, max_length=40, pattern=r"^[A-Z0-9-]+$")]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=100)]


class BillerOut(BaseModel):
    code: str
    name: str
    category: str
    customer_reference_label: str


class BillerAdminOut(BillerOut):
    enabled: bool


class BillerAvailabilityIn(BaseModel):
    enabled: bool


class ProviderConfigIn(BaseModel):
    mode: Literal["mock", "disabled"]


class ProviderConfigOut(BaseModel):
    mode: Literal["mock", "disabled"]
    source: Literal["environment", "database"]
    updated_by: uuid.UUID | None
    updated_at: datetime | None


class BillFetchIn(BaseModel):
    biller_code: BillerCode
    customer_reference: Reference


class BillFetchOut(BaseModel):
    id: uuid.UUID
    biller_code: str
    biller_name: str
    bill_reference: str
    amount_paise: int
    summary: str
    expires_at: datetime


class PaymentIn(BaseModel):
    bill_fetch_id: uuid.UUID
    customer_reference: Reference
    idempotency_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PaymentOut(BaseModel):
    id: uuid.UUID
    biller_code: str
    biller_name: str
    bill_reference: str
    amount_paise: int
    commission_bps: int
    commission_paise: int
    status: Literal["PENDING", "SUCCEEDED", "FAILED", "UNKNOWN", "REFUND_PENDING", "REFUNDED"]
    provider_reference: str | None
    ledger_transaction_id: uuid.UUID | None
    created_at: datetime


class PaymentPage(BaseModel):
    items: list[PaymentOut]
    total: int
    page: int
    page_size: int


class WebhookIn(BaseModel):
    event_id: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    payment_id: uuid.UUID
    status: Literal["SUCCESS", "FAILED"]
    amount_paise: int = Field(gt=0)
    provider_reference: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
