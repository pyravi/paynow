import uuid
from datetime import datetime

from pydantic import BaseModel


class BalanceOut(BaseModel):
    posted_paise: int
    reserved_paise: int
    available_paise: int


class StatementRow(BaseModel):
    entry_id: int
    transaction_id: uuid.UUID
    posted_at: datetime
    kind: str
    description: str
    reference_type: str | None
    reference_id: str | None
    direction: str
    amount_paise: int
    balance_after_paise: int


class StatementPage(BaseModel):
    items: list[StatementRow]
    total: int
    page: int
    page_size: int
    balance: BalanceOut


class AccountOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    account_type: str
    owner_type: str
    merchant_id: uuid.UUID | None
    merchant_code: str | None
    allow_negative: bool
    posted_paise: int
    reserved_paise: int
    available_paise: int


class AccountPage(BaseModel):
    items: list[AccountOut]
    total: int
    page: int
    page_size: int


class EntryOut(BaseModel):
    id: int
    account_id: uuid.UUID
    account_code: str
    account_name: str
    direction: str
    amount_paise: int
    balance_after_paise: int


class TransactionOut(BaseModel):
    id: uuid.UUID
    kind: str
    description: str
    reference_type: str | None
    reference_id: str | None
    posted_at: datetime
    reverses_transaction_id: uuid.UUID | None
    entries: list[EntryOut]


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


class IntegrityOut(BaseModel):
    transactions: int
    entries: int
    total_debits_paise: int
    total_credits_paise: int
    balanced: bool
    accounts_checked: int
    projection_mismatches: int
