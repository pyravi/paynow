# Fund flow and ledger

Status: the ledger engine is built and tested (Sprint 3). Funding and BBPS flows that use it come in Sprints 4 and 5.
The account mapping below is a proposal that **finance and compliance must confirm**. The platform may not legally
hold the money; the ledger records entitlements, not custody.

## Rules

1. Integer paise only (BIGINT). No floats, no rounding inside the ledger.
2. Every transaction balances: total debits = total credits. Enforced in code and by a deferred database trigger.
3. Posted entries are never updated or deleted (database trigger). Corrections are new compensating transactions.
4. Every operation has an idempotency key. Same key and same request returns the original result; same key with a different request is a 409.
5. Balance rows are locked in a fixed order before any check, so concurrent requests on one account are serialised and cannot overspend it.
6. Ledger functions never commit. The caller commits, so a funding approval, its ledger posting and its audit row are atomic.
7. A merchant wallet can never go negative (service check plus database trigger). Reversing a credit whose money was already spent is refused and needs manual review.
8. Nothing outside `app/modules/ledger/service.py` changes balances. There is no HTTP endpoint that moves money yet.

## Accounts

| Account | Type | Normal side | Meaning |
|---|---|---|---|
| MERCHANT:{id} | Liability | Credit | What the platform owes the merchant (wallet). Never negative |
| SYS:FUNDING_CLEARING | Asset | Debit | Money received for merchants, not yet settled elsewhere |
| SYS:PROVIDER_PAYABLE | Liability | Credit | Owed to the BBPS provider for bills paid |
| SYS:COMMISSION_EXPENSE | Expense | Debit | Commission credited to merchants |
| SYS:FEES_INCOME | Income | Credit | Fees earned |
| SYS:SUSPENSE | Asset | Debit | Unmatched or unexplained items |

## Planned postings (to be implemented in later sprints)

| Event | Debit | Credit |
|---|---|---|
| Approved funding | SYS:FUNDING_CLEARING | MERCHANT |
| Bill payment (after hold) | MERCHANT (via held amount) | SYS:PROVIDER_PAYABLE |
| Failed payment | release the hold (no posting) | |
| Refund or reversal | exact opposite of the original | |
| Commission | SYS:COMMISSION_EXPENSE | MERCHANT |

## Hold lifecycle (reserved balance)

`reserve` (needs available balance) → `commit_hold` (posts the debit, consumes the reservation) or `release_hold` (returns it).
Commit and release are safe to repeat; a released hold cannot be committed and a committed hold cannot be released.

## Integrity check

`GET /api/v1/admin/ledger/integrity` recomputes every account balance from the immutable entries and compares it with the stored
projection, and checks total debits equal total credits. It should be monitored and alerted on in production.
