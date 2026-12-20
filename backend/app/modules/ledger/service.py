"""Ledger posting engine. The ONLY code allowed to change balances.

Rules:
* Amounts are integer paise. Every transaction balances (debits == credits).
* Posted entries are never updated or deleted; corrections are new, compensating transactions.
* Every operation takes an idempotency key. Replaying the same request returns the original result;
  reusing a key with a different request is an error.
* Balance rows are locked (FOR UPDATE, in a fixed order) before anything is checked, so concurrent
  requests on one account are serialised and cannot overspend it.
* Functions here never commit. The caller owns the transaction, so a funding approval, its ledger posting
  and its audit row succeed or fail together.
"""

import hashlib
import json
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import IdempotencyConflict, InsufficientFunds, LedgerError
from app.core.time import utcnow
from app.modules.ledger.models import (
    CREDIT_NORMAL,
    LedgerAccount,
    LedgerBalance,
    LedgerEntry,
    LedgerHold,
    LedgerTransaction,
)

DEBIT, CREDIT = "DEBIT", "CREDIT"
MAX_AMOUNT_PAISE = 10**13  # Rs 100,000 crore: a sanity ceiling, not a business limit

SYSTEM_ACCOUNTS: dict[str, tuple[str, str]] = {
    # code: (name, account_type). Accounting treatment must be confirmed with finance/compliance.
    "SYS:FUNDING_CLEARING": ("Funding clearing (money received for merchants)", "ASSET"),
    "SYS:PROVIDER_PAYABLE": ("Payable to BBPS provider", "LIABILITY"),
    "SYS:COMMISSION_EXPENSE": ("Merchant commission expense", "EXPENSE"),
    "SYS:FEES_INCOME": ("Fees income", "INCOME"),
    "SYS:SUSPENSE": ("Suspense (unmatched items)", "ASSET"),
}


@dataclass(frozen=True)
class Line:
    account_id: uuid.UUID
    direction: str
    amount_paise: int


@dataclass(frozen=True)
class Balance:
    posted_paise: int
    reserved_paise: int

    @property
    def available_paise(self) -> int:
        return self.posted_paise - self.reserved_paise


def debit(account_id: uuid.UUID, amount_paise: int) -> Line:
    return Line(account_id, DEBIT, amount_paise)


def credit(account_id: uuid.UUID, amount_paise: int) -> Line:
    return Line(account_id, CREDIT, amount_paise)


# ---- helpers ---------------------------------------------------------------------------------


def _hash(payload: object) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _signed(account_type: str, direction: str, amount: int) -> int:
    """Effect on the account's normal-side balance."""
    normal = CREDIT if account_type in CREDIT_NORMAL else DEBIT
    return amount if direction == normal else -amount


def _validate_lines(lines: Sequence[Line]) -> None:
    if len(lines) < 2:
        raise LedgerError("A ledger transaction needs at least two lines")
    for ln in lines:
        if ln.direction not in (DEBIT, CREDIT):
            raise LedgerError("Direction must be DEBIT or CREDIT")
        if not isinstance(ln.amount_paise, int) or isinstance(ln.amount_paise, bool):
            raise LedgerError("Amounts must be integer paise")
        if ln.amount_paise <= 0 or ln.amount_paise > MAX_AMOUNT_PAISE:
            raise LedgerError("Amount must be a positive number of paise within limits")
    debits = sum(ln.amount_paise for ln in lines if ln.direction == DEBIT)
    credits = sum(ln.amount_paise for ln in lines if ln.direction == CREDIT)
    if debits != credits:
        raise LedgerError(f"Unbalanced transaction: debits {debits} != credits {credits}")


def _lines_payload(lines: Iterable[Line]) -> list[list[object]]:
    return [[str(ln.account_id), ln.direction, ln.amount_paise] for ln in lines]


def _lock_balances(db: Session, account_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, LedgerBalance]:
    """Lock balance rows in a fixed order (prevents deadlocks) and return them."""
    ids = sorted(set(account_ids))
    rows = db.scalars(
        select(LedgerBalance)
        .where(LedgerBalance.account_id.in_(ids))
        .order_by(LedgerBalance.account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    found = {r.account_id: r for r in rows}
    if len(found) != len(ids):
        raise LedgerError("Unknown ledger account")
    return found


def _accounts(db: Session, account_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, LedgerAccount]:
    ids = set(account_ids)
    rows = db.scalars(select(LedgerAccount).where(LedgerAccount.id.in_(ids))).all()
    found = {a.id: a for a in rows}
    if len(found) != len(ids):
        raise LedgerError("Unknown ledger account")
    return found


# ---- accounts --------------------------------------------------------------------------------


def _create_account(db: Session, **fields: object) -> LedgerAccount:
    account = LedgerAccount(**fields)
    db.add(account)
    db.flush()
    db.add(LedgerBalance(account_id=account.id, posted_paise=0, reserved_paise=0))
    db.flush()
    return account


def ensure_system_accounts(db: Session) -> dict[str, LedgerAccount]:
    existing = {a.code: a for a in db.scalars(select(LedgerAccount).where(LedgerAccount.owner_type == "SYSTEM"))}
    for code, (name, account_type) in SYSTEM_ACCOUNTS.items():
        if code not in existing:
            existing[code] = _create_account(
                db, code=code, name=name, account_type=account_type, owner_type="SYSTEM", allow_negative=True
            )
    return existing


def system_account(db: Session, code: str) -> LedgerAccount:
    account = db.scalar(select(LedgerAccount).where(LedgerAccount.code == code))
    if account is None:
        raise LedgerError(f"System account {code} is missing; run the bootstrap command")
    return account


def ensure_merchant_account(db: Session, merchant_id: uuid.UUID) -> LedgerAccount:
    """The merchant's entitlement account (what the platform owes the merchant). Never negative."""
    account = db.scalar(select(LedgerAccount).where(LedgerAccount.merchant_id == merchant_id))
    if account is not None:
        return account
    try:
        with db.begin_nested():
            return _create_account(
                db,
                code=f"MERCHANT:{merchant_id}",
                name="Merchant entitlement",
                account_type="LIABILITY",
                owner_type="MERCHANT",
                merchant_id=merchant_id,
                allow_negative=False,
            )
    except IntegrityError:  # created concurrently by another request
        found = db.scalar(select(LedgerAccount).where(LedgerAccount.merchant_id == merchant_id))
        if found is None:
            raise
        return found


def get_balance(db: Session, account_id: uuid.UUID) -> Balance:
    row = db.get(LedgerBalance, account_id, populate_existing=True)
    if row is None:
        raise LedgerError("Unknown ledger account")
    return Balance(row.posted_paise, row.reserved_paise)


# ---- posting ---------------------------------------------------------------------------------


def _post(
    db: Session,
    *,
    kind: str,
    lines: Sequence[Line],
    idempotency_key: str,
    reference_type: str | None,
    reference_id: str | None,
    description: str,
    actor_user_id: uuid.UUID | None,
    reverses_id: uuid.UUID | None = None,
    consume_reserved: dict[uuid.UUID, int] | None = None,
    locked: dict[uuid.UUID, LedgerBalance] | None = None,
) -> LedgerTransaction:
    _validate_lines(lines)
    if not idempotency_key or len(idempotency_key) > 100:
        raise LedgerError("An idempotency key (1-100 characters) is required")
    consume = consume_reserved or {}
    request_hash = _hash(
        {"kind": kind, "lines": _lines_payload(lines), "ref": [reference_type, reference_id], "rev": str(reverses_id)}
    )

    account_ids = {ln.account_id for ln in lines}
    balances = locked or _lock_balances(db, account_ids)  # lock FIRST: concurrent twins queue here
    accounts = _accounts(db, account_ids)

    existing = db.scalar(select(LedgerTransaction).where(LedgerTransaction.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict("This idempotency key was already used for a different request")
        return existing  # exact replay: same result, nothing posted twice

    for account in accounts.values():
        if not account.is_active:
            raise LedgerError(f"Ledger account {account.code} is not active")

    txn = LedgerTransaction(
        kind=kind,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description[:255],
        reverses_transaction_id=reverses_id,
        created_by=actor_user_id,
        posted_at=utcnow(),
    )
    db.add(txn)
    db.flush()

    running = {aid: bal.posted_paise for aid, bal in balances.items()}
    for ln in lines:
        account = accounts[ln.account_id]
        running[ln.account_id] += _signed(account.account_type, ln.direction, ln.amount_paise)
        db.add(
            LedgerEntry(
                transaction_id=txn.id,
                account_id=ln.account_id,
                direction=ln.direction,
                amount_paise=ln.amount_paise,
                balance_after_paise=running[ln.account_id],
            )
        )

    for aid, bal in balances.items():
        account = accounts[aid]
        new_reserved = bal.reserved_paise - consume.get(aid, 0)
        if new_reserved < 0:
            raise LedgerError("Reserved balance would become negative")
        if not account.allow_negative and running[aid] - new_reserved < 0:
            raise InsufficientFunds("Insufficient available balance")
        bal.posted_paise = running[aid]
        bal.reserved_paise = new_reserved
    db.flush()
    return txn


def post_transaction(
    db: Session,
    *,
    kind: str,
    lines: Sequence[Line],
    idempotency_key: str,
    reference_type: str | None = None,
    reference_id: str | None = None,
    description: str = "",
    actor_user_id: uuid.UUID | None = None,
) -> LedgerTransaction:
    """Post a balanced set of debit and credit lines exactly once."""
    return _post(
        db,
        kind=kind,
        lines=lines,
        idempotency_key=idempotency_key,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        actor_user_id=actor_user_id,
    )


def settle_provider_payable(
    db: Session,
    *,
    amount_paise: int,
    idempotency_key: str,
    reference_id: str,
    actor_user_id: uuid.UUID,
) -> LedgerTransaction:
    """Post an approved provider payout without allowing the payable to go below zero."""
    payable = system_account(db, "SYS:PROVIDER_PAYABLE")
    clearing = system_account(db, "SYS:FUNDING_CLEARING")
    balances = _lock_balances(db, [payable.id, clearing.id])
    if (
        not isinstance(amount_paise, int)
        or isinstance(amount_paise, bool)
        or amount_paise <= 0
        or amount_paise > MAX_AMOUNT_PAISE
        or balances[payable.id].posted_paise < amount_paise
    ):
        raise InsufficientFunds("Settlement exceeds the available provider payable")
    return _post(
        db,
        kind="PROVIDER_SETTLEMENT",
        lines=[debit(payable.id, amount_paise), credit(clearing.id, amount_paise)],
        idempotency_key=idempotency_key,
        reference_type="PROVIDER_SETTLEMENT",
        reference_id=reference_id,
        description="Checker-approved provider settlement",
        actor_user_id=actor_user_id,
        locked=balances,
    )


def reverse_transaction(
    db: Session,
    *,
    transaction_id: uuid.UUID,
    idempotency_key: str,
    reason: str,
    actor_user_id: uuid.UUID | None = None,
) -> LedgerTransaction:
    """Undo a posted transaction with a compensating one (never edits history). One reversal per transaction."""
    original = db.get(LedgerTransaction, transaction_id)
    if original is None:
        raise LedgerError("Transaction not found")
    if original.kind == "REVERSAL":
        raise LedgerError("A reversal cannot itself be reversed; post a new transaction instead")
    entries = db.scalars(
        select(LedgerEntry).where(LedgerEntry.transaction_id == original.id).order_by(LedgerEntry.id)
    ).all()
    lines = [Line(e.account_id, CREDIT if e.direction == DEBIT else DEBIT, e.amount_paise) for e in entries]
    balances = _lock_balances(db, {ln.account_id for ln in lines})
    already = db.scalar(select(LedgerTransaction).where(LedgerTransaction.reverses_transaction_id == original.id))
    if already is not None and already.idempotency_key != idempotency_key:
        raise LedgerError("This transaction has already been reversed")
    return _post(
        db,
        kind="REVERSAL",
        lines=lines,
        idempotency_key=idempotency_key,
        reference_type="LEDGER_TRANSACTION",
        reference_id=str(original.id),
        description=f"Reversal: {reason}",
        actor_user_id=actor_user_id,
        reverses_id=original.id,
        locked=balances,
    )


# ---- holds (reserved balance) ----------------------------------------------------------------


def reserve(
    db: Session,
    *,
    account_id: uuid.UUID,
    amount_paise: int,
    idempotency_key: str,
    reference_type: str | None = None,
    reference_id: str | None = None,
) -> LedgerHold:
    """Set aside available balance. Fails if the account cannot cover it."""
    if not isinstance(amount_paise, int) or amount_paise <= 0 or amount_paise > MAX_AMOUNT_PAISE:
        raise LedgerError("Amount must be a positive integer number of paise")
    balance = _lock_balances(db, [account_id])[account_id]
    request_hash = _hash([str(account_id), amount_paise, reference_type, reference_id])
    existing = db.scalar(select(LedgerHold).where(LedgerHold.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict("This idempotency key was already used for a different request")
        return existing
    account = _accounts(db, [account_id])[account_id]
    if not account.is_active:
        raise LedgerError("Ledger account is not active")
    if not account.allow_negative and balance.posted_paise - balance.reserved_paise < amount_paise:
        raise InsufficientFunds("Insufficient available balance")
    hold = LedgerHold(
        account_id=account_id,
        amount_paise=amount_paise,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        reference_type=reference_type,
        reference_id=reference_id,
    )
    db.add(hold)
    balance.reserved_paise += amount_paise
    db.flush()
    return hold


def _lock_hold(db: Session, hold_id: uuid.UUID) -> tuple[LedgerHold, LedgerBalance]:
    hold = db.get(LedgerHold, hold_id)
    if hold is None:
        raise LedgerError("Hold not found")
    balance = _lock_balances(db, [hold.account_id])[hold.account_id]  # lock the account, then re-read the hold
    db.refresh(hold)
    return hold, balance


def release_hold(db: Session, *, hold_id: uuid.UUID) -> LedgerHold:
    """Give the reserved amount back (for example the payment failed). Safe to repeat."""
    hold, balance = _lock_hold(db, hold_id)
    if hold.status == "RELEASED":
        return hold
    if hold.status == "COMMITTED":
        raise LedgerError("This hold was already committed and cannot be released")
    hold.status = "RELEASED"
    hold.resolved_at = utcnow()
    balance.reserved_paise -= hold.amount_paise
    db.flush()
    return hold


def commit_hold(
    db: Session,
    *,
    hold_id: uuid.UUID,
    counter_lines: Sequence[Line],
    kind: str,
    idempotency_key: str,
    description: str = "",
    actor_user_id: uuid.UUID | None = None,
) -> LedgerTransaction:
    """Turn a hold into a real posting: debit the held account for the held amount, credit counter_lines."""
    hold, balance = _lock_hold(db, hold_id)
    if hold.status == "RELEASED":
        raise LedgerError("This hold was released and cannot be committed")
    lines = [Line(hold.account_id, DEBIT, hold.amount_paise), *counter_lines]
    if hold.status == "COMMITTED":
        txn = db.get(LedgerTransaction, hold.transaction_id) if hold.transaction_id else None
        if txn is None or txn.idempotency_key != idempotency_key:
            raise LedgerError("This hold was already committed")
        return _post(  # same key + same lines returns the same transaction
            db,
            kind=kind,
            lines=lines,
            idempotency_key=idempotency_key,
            reference_type=hold.reference_type,
            reference_id=hold.reference_id,
            description=description,
            actor_user_id=actor_user_id,
        )
    account_ids = {ln.account_id for ln in lines}
    locked = _lock_balances(db, account_ids)
    txn = _post(
        db,
        kind=kind,
        lines=lines,
        idempotency_key=idempotency_key,
        reference_type=hold.reference_type,
        reference_id=hold.reference_id,
        description=description,
        actor_user_id=actor_user_id,
        consume_reserved={hold.account_id: hold.amount_paise},
        locked=locked,
    )
    hold.status = "COMMITTED"
    hold.resolved_at = utcnow()
    hold.transaction_id = txn.id
    db.flush()
    return txn
