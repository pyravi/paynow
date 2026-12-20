import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbDep, Principal, require_permissions
from app.core.errors import Forbidden, NotFound
from app.modules.ledger import queries
from app.modules.ledger.schemas import (
    AccountPage,
    BalanceOut,
    IntegrityOut,
    StatementPage,
    TransactionOut,
    TransactionPage,
)

router = APIRouter(tags=["ledger"])

OwnLedger = Annotated[Principal, Depends(require_permissions("ledger:read_own"))]
AdminLedger = Annotated[Principal, Depends(require_permissions("ledger:read"))]


def _own_merchant(principal: Principal) -> uuid.UUID:
    if principal.merchant_id is None:
        raise Forbidden("A merchant account is required")
    return principal.merchant_id


@router.get("/merchant/ledger/balance", response_model=BalanceOut)
def my_balance(principal: OwnLedger, db: DbDep) -> BalanceOut:
    return queries.merchant_balance(db, _own_merchant(principal))[1]


@router.get("/merchant/ledger/statement", response_model=StatementPage)
def my_statement(
    principal: OwnLedger,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> StatementPage:
    # The account is derived from the signed-in merchant; no account id is ever accepted from the client.
    account_id, balance = queries.merchant_balance(db, _own_merchant(principal))
    if account_id is None:
        return StatementPage(items=[], total=0, page=page, page_size=page_size, balance=balance)
    items, total = queries.statement(db, account_id, page, page_size)
    return StatementPage(items=items, total=total, page=page, page_size=page_size, balance=balance)


@router.get("/admin/ledger/accounts", response_model=AccountPage)
def accounts(
    _: AdminLedger,
    db: DbDep,
    q: str | None = Query(None, max_length=100),
    owner_type: str | None = Query(None, pattern="^(SYSTEM|MERCHANT)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AccountPage:
    items, total = queries.list_accounts(db, q=q, owner_type=owner_type, page=page, page_size=page_size)
    return AccountPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/ledger/transactions", response_model=TransactionPage)
def transactions(
    _: AdminLedger,
    db: DbDep,
    account_id: uuid.UUID | None = None,
    kind: str | None = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> TransactionPage:
    items, total = queries.list_transactions(db, account_id=account_id, kind=kind, page=page, page_size=page_size)
    return TransactionPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/ledger/transactions/{transaction_id}", response_model=TransactionOut)
def transaction(transaction_id: uuid.UUID, _: AdminLedger, db: DbDep) -> TransactionOut:
    found = queries.get_transaction(db, transaction_id)
    if found is None:
        raise NotFound("Transaction not found")
    return found


@router.get("/admin/ledger/integrity", response_model=IntegrityOut)
def integrity(_: AdminLedger, db: DbDep) -> IntegrityOut:
    return queries.integrity(db)
