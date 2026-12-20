import random
import threading
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import IdempotencyConflict, InsufficientFunds, LedgerError
from app.db.session import SessionLocal
from app.modules.ledger import queries
from app.modules.ledger import service as ledger
from app.modules.ledger.models import LedgerEntry, LedgerTransaction
from app.modules.merchants.models import Merchant

_n = 0


def wallet(db: Session):
    """A merchant with its wallet account (never negative)."""
    global _n
    _n += 1
    m = Merchant(
        code=f"MRCT{uuid.uuid4().hex[:8]}",
        legal_name="Ledger Test",
        email=f"l{_n}-{uuid.uuid4().hex[:6]}@m.example.com",
        mobile="9876500000",
    )
    db.add(m)
    db.flush()
    acct = ledger.ensure_merchant_account(db, m.id)
    db.commit()
    return acct


def sysacct(db: Session, code: str):
    return ledger.system_account(db, code)


def fund(db: Session, acct, paise: int, key: str | None = None):
    clearing = sysacct(db, "SYS:FUNDING_CLEARING")
    txn = ledger.post_transaction(
        db,
        kind="FUNDING_CREDIT",
        idempotency_key=key or f"fund-{uuid.uuid4()}",
        lines=[ledger.debit(clearing.id, paise), ledger.credit(acct.id, paise)],
    )
    db.commit()
    return txn


def bal(db: Session, acct):
    db.expire_all()
    return ledger.get_balance(db, acct.id)


# ---- posting rules -----------------------------------------------------------------------------


def test_balanced_posting_updates_balances_and_entries(db):
    w = wallet(db)
    txn = fund(db, w, 50_000)
    assert bal(db, w).posted_paise == 50_000 and bal(db, w).available_paise == 50_000
    clearing = sysacct(db, "SYS:FUNDING_CLEARING")
    assert bal(db, clearing).posted_paise == 50_000  # asset is debit-normal
    entries = db.query(LedgerEntry).filter_by(transaction_id=txn.id).all()
    assert sorted(e.direction for e in entries) == ["CREDIT", "DEBIT"]
    assert {e.balance_after_paise for e in entries} == {50_000}


def test_unbalanced_and_malformed_postings_are_rejected(db):
    w, clearing = wallet(db), sysacct(db, "SYS:FUNDING_CLEARING")
    bad = [
        [ledger.debit(clearing.id, 100), ledger.credit(w.id, 99)],
        [ledger.debit(clearing.id, 100)],
        [ledger.debit(clearing.id, 0), ledger.credit(w.id, 0)],
        [ledger.debit(clearing.id, -5), ledger.credit(w.id, -5)],
        [ledger.debit(clearing.id, 10.5), ledger.credit(w.id, 10.5)],  # type: ignore[arg-type]
        [ledger.debit(clearing.id, True), ledger.credit(w.id, True)],  # type: ignore[arg-type]
    ]
    for i, lines in enumerate(bad):
        with pytest.raises(LedgerError):
            ledger.post_transaction(db, kind="X", idempotency_key=f"bad-{i}", lines=lines)
        db.rollback()
    assert db.query(LedgerTransaction).count() == 0


def test_database_itself_rejects_unbalanced_and_empty_transactions(db):
    w = wallet(db)
    tid = uuid.uuid4()
    db.execute(
        text("INSERT INTO ledger_transactions (id, kind, idempotency_key, request_hash) VALUES (:i,'X','raw-1','h')"),
        {"i": tid},
    )
    db.execute(
        text(
            "INSERT INTO ledger_entries (transaction_id, account_id, direction, amount_paise, balance_after_paise) VALUES (:t,:a,'CREDIT',100,100)"
        ),
        {"t": tid, "a": w.id},
    )
    with pytest.raises(DBAPIError):
        db.commit()  # deferred trigger: debits != credits
    db.rollback()
    db.execute(
        text("INSERT INTO ledger_transactions (id, kind, idempotency_key, request_hash) VALUES (:i,'X','raw-2','h')"),
        {"i": uuid.uuid4()},
    )
    with pytest.raises(DBAPIError):
        db.commit()  # a header with no entries is refused too
    db.rollback()


def test_posted_data_is_immutable_in_the_database(db):
    fund(db, wallet(db), 1_000)
    for stmt in (
        "UPDATE ledger_entries SET amount_paise = 1",
        "DELETE FROM ledger_entries",
        "UPDATE ledger_transactions SET kind = 'HACK'",
        "DELETE FROM ledger_transactions",
    ):
        with pytest.raises(DBAPIError):
            db.execute(text(stmt))
        db.rollback()


def test_database_blocks_a_negative_merchant_balance_even_if_the_service_is_bypassed(db):
    w = wallet(db)
    fund(db, w, 1_000)
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE ledger_balances SET posted_paise = -1 WHERE account_id = :a"), {"a": w.id})
        db.commit()
    db.rollback()


# ---- idempotency -------------------------------------------------------------------------------


def test_replaying_the_same_posting_credits_only_once(db):
    w, clearing = wallet(db), sysacct(db, "SYS:FUNDING_CLEARING")
    lines = [ledger.debit(clearing.id, 7_000), ledger.credit(w.id, 7_000)]
    a = ledger.post_transaction(db, kind="FUNDING_CREDIT", idempotency_key="fund-utr-1", lines=lines)
    db.commit()
    b = ledger.post_transaction(db, kind="FUNDING_CREDIT", idempotency_key="fund-utr-1", lines=lines)
    db.commit()
    assert a.id == b.id
    assert bal(db, w).posted_paise == 7_000
    assert db.query(LedgerTransaction).count() == 1


def test_reusing_a_key_for_a_different_request_is_a_conflict(db):
    w, clearing = wallet(db), sysacct(db, "SYS:FUNDING_CLEARING")
    ledger.post_transaction(
        db,
        kind="FUNDING_CREDIT",
        idempotency_key="k1",
        lines=[ledger.debit(clearing.id, 100), ledger.credit(w.id, 100)],
    )
    db.commit()
    with pytest.raises(IdempotencyConflict):
        ledger.post_transaction(
            db,
            kind="FUNDING_CREDIT",
            idempotency_key="k1",
            lines=[ledger.debit(clearing.id, 200), ledger.credit(w.id, 200)],
        )
    db.rollback()
    assert bal(db, w).posted_paise == 100


def run_threads(n, target):
    results, errors = [], []

    def worker(i):
        try:
            with SessionLocal() as s:
                results.append(target(s, i))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results, errors


def test_concurrent_identical_requests_post_exactly_once(db):
    w, clearing = wallet(db), sysacct(db, "SYS:FUNDING_CLEARING")
    lines = [ledger.debit(clearing.id, 9_000), ledger.credit(w.id, 9_000)]

    def go(s, _i):
        txn = ledger.post_transaction(s, kind="FUNDING_CREDIT", idempotency_key="same-key", lines=lines)
        s.commit()
        return txn.id

    results, errors = run_threads(6, go)
    assert not errors and len(set(results)) == 1
    assert bal(db, w).posted_paise == 9_000


# ---- available balance, reservations -----------------------------------------------------------


def test_cannot_debit_more_than_available(db):
    w, prov = wallet(db), sysacct(db, "SYS:PROVIDER_PAYABLE")
    fund(db, w, 1_000)
    with pytest.raises(InsufficientFunds):
        ledger.post_transaction(
            db,
            kind="BILL_PAYMENT",
            idempotency_key="p1",
            lines=[ledger.debit(w.id, 1_001), ledger.credit(prov.id, 1_001)],
        )
    db.rollback()
    assert bal(db, w).posted_paise == 1_000


def test_reservation_reduces_available_and_blocks_overspend(db):
    w = wallet(db)
    fund(db, w, 10_000)
    ledger.reserve(db, account_id=w.id, amount_paise=6_000, idempotency_key="r1")
    db.commit()
    b = bal(db, w)
    assert (b.posted_paise, b.reserved_paise, b.available_paise) == (10_000, 6_000, 4_000)
    with pytest.raises(InsufficientFunds):
        ledger.reserve(db, account_id=w.id, amount_paise=4_001, idempotency_key="r2")
    db.rollback()


def test_concurrent_reservations_cannot_overspend(db):
    w = wallet(db)
    fund(db, w, 10_000)

    def go(s, i):
        try:
            ledger.reserve(s, account_id=w.id, amount_paise=3_000, idempotency_key=f"race-{i}")
            s.commit()
            return "ok"
        except InsufficientFunds:
            s.rollback()
            return "refused"

    results, errors = run_threads(10, go)
    assert not errors
    assert results.count("ok") == 3 and results.count("refused") == 7
    b = bal(db, w)
    assert b.reserved_paise == 9_000 and b.available_paise == 1_000


def test_replaying_a_reservation_does_not_reserve_twice(db):
    w = wallet(db)
    fund(db, w, 10_000)
    a = ledger.reserve(db, account_id=w.id, amount_paise=2_000, idempotency_key="rr")
    db.commit()
    b = ledger.reserve(db, account_id=w.id, amount_paise=2_000, idempotency_key="rr")
    db.commit()
    assert a.id == b.id and bal(db, w).reserved_paise == 2_000
    with pytest.raises(IdempotencyConflict):
        ledger.reserve(db, account_id=w.id, amount_paise=3_000, idempotency_key="rr")
    db.rollback()


def test_failed_payment_releases_the_hold(db):
    w = wallet(db)
    fund(db, w, 5_000)
    hold = ledger.reserve(db, account_id=w.id, amount_paise=5_000, idempotency_key="pay-1")
    db.commit()
    assert bal(db, w).available_paise == 0
    ledger.release_hold(db, hold_id=hold.id)
    db.commit()
    assert bal(db, w).available_paise == 5_000 and bal(db, w).reserved_paise == 0
    ledger.release_hold(db, hold_id=hold.id)  # safe to repeat
    db.commit()
    assert bal(db, w).reserved_paise == 0
    with pytest.raises(LedgerError):
        ledger.commit_hold(db, hold_id=hold.id, counter_lines=[], kind="BILL_PAYMENT", idempotency_key="x")
    db.rollback()


def test_committing_a_hold_posts_and_consumes_the_reservation(db):
    w, prov = wallet(db), sysacct(db, "SYS:PROVIDER_PAYABLE")
    fund(db, w, 10_000)
    hold = ledger.reserve(db, account_id=w.id, amount_paise=4_000, idempotency_key="bill-1")
    db.commit()
    txn = ledger.commit_hold(
        db,
        hold_id=hold.id,
        counter_lines=[ledger.credit(prov.id, 4_000)],
        kind="BILL_PAYMENT",
        idempotency_key="bill-1-commit",
    )
    db.commit()
    b = bal(db, w)
    assert (b.posted_paise, b.reserved_paise, b.available_paise) == (6_000, 0, 6_000)
    again = ledger.commit_hold(
        db,
        hold_id=hold.id,
        counter_lines=[ledger.credit(prov.id, 4_000)],
        kind="BILL_PAYMENT",
        idempotency_key="bill-1-commit",
    )
    db.commit()
    assert again.id == txn.id and bal(db, w).posted_paise == 6_000  # replay is harmless
    with pytest.raises(LedgerError):
        ledger.release_hold(db, hold_id=hold.id)  # already committed
    db.rollback()


# ---- reversal and refund -----------------------------------------------------------------------


def test_reversal_restores_balances_and_happens_only_once(db):
    w, prov = wallet(db), sysacct(db, "SYS:PROVIDER_PAYABLE")
    fund(db, w, 10_000)
    pay = ledger.post_transaction(
        db,
        kind="BILL_PAYMENT",
        idempotency_key="pay-x",
        lines=[ledger.debit(w.id, 3_000), ledger.credit(prov.id, 3_000)],
    )
    db.commit()
    assert bal(db, w).posted_paise == 7_000
    rev = ledger.reverse_transaction(db, transaction_id=pay.id, idempotency_key="rev-1", reason="provider failed")
    db.commit()
    assert bal(db, w).posted_paise == 10_000 and bal(db, prov).posted_paise == 0
    assert rev.kind == "REVERSAL" and rev.reverses_transaction_id == pay.id
    again = ledger.reverse_transaction(db, transaction_id=pay.id, idempotency_key="rev-1", reason="retry")
    db.commit()
    assert again.id == rev.id
    with pytest.raises(LedgerError):
        ledger.reverse_transaction(db, transaction_id=pay.id, idempotency_key="rev-2", reason="again")
    db.rollback()
    with pytest.raises(LedgerError):
        ledger.reverse_transaction(db, transaction_id=rev.id, idempotency_key="rev-3", reason="undo the undo")
    db.rollback()
    assert bal(db, w).posted_paise == 10_000


def test_concurrent_reversals_apply_once(db):
    w, prov = wallet(db), sysacct(db, "SYS:PROVIDER_PAYABLE")
    fund(db, w, 10_000)
    pay = ledger.post_transaction(
        db,
        kind="BILL_PAYMENT",
        idempotency_key="pay-c",
        lines=[ledger.debit(w.id, 2_000), ledger.credit(prov.id, 2_000)],
    )
    db.commit()

    def go(s, i):
        try:
            ledger.reverse_transaction(s, transaction_id=pay.id, idempotency_key=f"rev-c-{i}", reason="race")
            s.commit()
            return "ok"
        except LedgerError:
            s.rollback()
            return "refused"

    results, errors = run_threads(5, go)
    assert not errors and results.count("ok") == 1
    assert bal(db, w).posted_paise == 10_000


def test_cannot_reverse_a_credit_whose_funds_were_already_spent(db):
    w, prov = wallet(db), sysacct(db, "SYS:PROVIDER_PAYABLE")
    credit_txn = fund(db, w, 10_000)
    ledger.post_transaction(
        db,
        kind="BILL_PAYMENT",
        idempotency_key="spend",
        lines=[ledger.debit(w.id, 9_000), ledger.credit(prov.id, 9_000)],
    )
    db.commit()
    with pytest.raises(InsufficientFunds):
        ledger.reverse_transaction(db, transaction_id=credit_txn.id, idempotency_key="rev-credit", reason="bad funding")
    db.rollback()
    assert bal(db, w).posted_paise == 1_000  # needs manual review, never a negative balance


# ---- atomicity and integrity -------------------------------------------------------------------


def test_rollback_leaves_no_trace(db):
    w, clearing = wallet(db), sysacct(db, "SYS:FUNDING_CLEARING")
    ledger.post_transaction(
        db,
        kind="FUNDING_CREDIT",
        idempotency_key="rb",
        lines=[ledger.debit(clearing.id, 500), ledger.credit(w.id, 500)],
    )
    ledger.reserve(db, account_id=w.id, amount_paise=100, idempotency_key="rb-hold")
    db.rollback()  # caller's later step failed
    assert db.query(LedgerTransaction).count() == 0 and db.query(LedgerEntry).count() == 0
    b = bal(db, w)
    assert (b.posted_paise, b.reserved_paise) == (0, 0)


def test_projection_always_matches_the_immutable_entries(db):
    rnd = random.Random(7)
    clearing, prov = sysacct(db, "SYS:FUNDING_CLEARING"), sysacct(db, "SYS:PROVIDER_PAYABLE")
    wallets = [wallet(db) for _ in range(3)]
    for w in wallets:
        fund(db, w, 100_000)
    holds, txns = [], []
    for i in range(60):
        w = rnd.choice(wallets)
        try:
            op = rnd.choice(["pay", "reserve", "release", "commit", "fund", "reverse"])
            if op == "pay":
                amount = rnd.randint(1, 40_000)
                lines = [ledger.debit(w.id, amount), ledger.credit(prov.id, amount)]
                txns.append(ledger.post_transaction(db, kind="BILL_PAYMENT", idempotency_key=f"o{i}", lines=lines))
            elif op == "reserve":
                holds.append(
                    ledger.reserve(db, account_id=w.id, amount_paise=rnd.randint(1, 30_000), idempotency_key=f"o{i}")
                )
            elif op == "release" and holds:
                ledger.release_hold(db, hold_id=rnd.choice(holds).id)
            elif op == "commit" and holds:
                h = rnd.choice(holds)
                ledger.commit_hold(
                    db,
                    hold_id=h.id,
                    counter_lines=[ledger.credit(prov.id, h.amount_paise)],
                    kind="BILL_PAYMENT",
                    idempotency_key=f"o{i}",
                )
            elif op == "fund":
                a = rnd.randint(1, 50_000)
                txns.append(
                    ledger.post_transaction(
                        db,
                        kind="FUNDING_CREDIT",
                        idempotency_key=f"o{i}",
                        lines=[ledger.debit(clearing.id, a), ledger.credit(w.id, a)],
                    )
                )
            elif op == "reverse" and txns:
                ledger.reverse_transaction(
                    db, transaction_id=rnd.choice(txns).id, idempotency_key=f"o{i}", reason="fuzz"
                )
            db.commit()
        except (LedgerError, InsufficientFunds):
            db.rollback()
    report = queries.integrity(db)
    assert report.balanced and report.projection_mismatches == 0 and report.entries > 0
    for w in wallets:
        b = bal(db, w)
        assert b.posted_paise >= 0 and b.reserved_paise >= 0 and b.available_paise >= 0
