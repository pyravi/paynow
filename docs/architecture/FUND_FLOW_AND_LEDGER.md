# Fund flow and ledger

Status: the ledger engine and Sprints 4–6 funding/payment workflows are implemented. The account mappings below are selected for
implementation; finance/compliance sign-off remains a production release gate. The platform may not legally hold the
money; the ledger records entitlements, not custody.

## Rules

1. Integer paise only (BIGINT). No floats, no rounding inside the ledger.
2. Every transaction balances: total debits = total credits. Enforced in code and by a deferred database trigger.
3. Posted entries are never updated or deleted (database trigger). Corrections are new compensating transactions.
4. Every operation has an idempotency key. Same key and same request returns the original result; same key with a different request is a 409.
5. Balance rows are locked in a fixed order before any check, so concurrent requests on one account are serialised and cannot overspend it.
6. Ledger functions never commit. The caller commits, so each workflow database phase, its ledger posting and audit row are atomic.
7. A merchant wallet can never go negative (service check plus database trigger). Reversing a credit whose money was already spent is refused and needs manual review.
8. Nothing outside `app/modules/ledger/service.py` changes balances. Funding, BBPS payments, refunds and provider settlements call the ledger service.

## Accounts

| Account | Type | Normal side | Meaning |
|---|---|---|---|
| MERCHANT:{id} | Liability | Credit | What the platform owes the merchant (wallet). Never negative |
| SYS:FUNDING_CLEARING | Asset | Debit | Money received for merchants, not yet settled elsewhere |
| SYS:PROVIDER_PAYABLE | Liability | Credit | Owed to the BBPS provider for bills paid |
| SYS:COMMISSION_EXPENSE | Expense | Debit | Commission credited to merchants |
| SYS:FEES_INCOME | Income | Credit | Fees earned |
| SYS:SUSPENSE | Asset | Debit | Unmatched or unexplained items |

## Postings

| Event | Debit | Credit |
|---|---|---|
| Checker-approved, UTR-matched funding | SYS:FUNDING_CLEARING | MERCHANT |
| Successful bill payment (after hold) | MERCHANT for gross bill amount; debit SYS:COMMISSION_EXPENSE for the commission | SYS:PROVIDER_PAYABLE for gross bill amount; credit MERCHANT for the commission |
| Failed payment | release the hold (no posting) | |
| Full provider-confirmed refund | exact opposite of the original payment posting | |
| Provider settlement after checker verifies external payout | SYS:PROVIDER_PAYABLE | SYS:FUNDING_CLEARING |

## Hold lifecycle (reserved balance)

`reserve` (needs available balance) → `commit_hold` (posts the debit, consumes the reservation) or `release_hold` (returns it).
Commit and release are safe to repeat; a released hold cannot be committed and a committed hold cannot be released.

## Funding approval controls

The merchant submits amount and UTR; operations imports a strict CSV statement and matches the exact UTR and integer-paise amount. A checker must differ from both the statement importer and matcher. Approval additionally requires an active merchant and an approved KYC case. The ledger posting, request state, statement-line state and audit event are committed atomically. Idempotency key: `funding:{request_id}`.

## BBPS payment, refund and settlement controls

- Bill fetches expire after 15 minutes and are single-use. The raw customer reference is not stored; only an HMAC is used to verify it at payment time.
- Payment initiation reserves the quoted amount and commits the reservation before calling the adapter. Success commits the hold; definite provider failure releases it; timeout/unknown leaves it reserved. Inquiry and signed webhooks resolve status. The platform never blindly retries.
- Commission rate and amount are snapshotted with each payment. Rates are per-biller basis points and start at zero. Finance approval remains required.
- Only a full refund is supported. Provider-confirmed refund success triggers a compensating reversal of the entire original payment. A dispute does not hold funds or change the ledger.
- A settlement request alone does not move balances. A different checker must enter the bank UTR after verifying the external payout; only then does the ledger debit provider payable and credit funding clearing.
- The provider settlement and commission mappings are implementation defaults, not authorization to handle real funds. Finance/legal sign-off and a selected BBPS partner are required before production.

## Integrity check

`GET /api/v1/admin/ledger/integrity` recomputes every account balance from the immutable entries and compares it with the stored
projection, and checks total debits equal total credits. It should be monitored and alerted on in production.
