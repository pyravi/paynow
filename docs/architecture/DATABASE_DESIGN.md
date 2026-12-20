# Database design

PostgreSQL, UUID primary keys, timestamptz, explicit constraints, migrations only through Alembic.
Money is stored as integer paise.

```mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ login_attempts : "attempts"
  users }o--o{ roles : user_roles
  roles }o--o{ permissions : role_permissions
  merchants ||--o| merchant_profiles : has
  merchants ||--o{ merchant_users : members
  users ||--o| merchant_users : "belongs to one merchant"
  users ||--o{ merchants : created_by
  merchants ||--o{ kyc_cases : verifies
  kyc_cases ||--o{ kyc_evidence : contains
  merchants ||--o{ funding_requests : requests
  bank_statement_imports ||--o{ bank_statement_lines : contains
  funding_requests ||--o| bank_statement_lines : matches
  merchants ||--o{ bbps_bill_fetches : fetches
  bbps_bill_fetches ||--o| bbps_payments : consumes
  merchants ||--o{ bbps_payments : pays
  bbps_payments ||--o| refund_requests : refunds
  bbps_payments ||--o| bbps_disputes : disputes
  reconciliation_runs ||--o{ reconciliation_lines : compares
  users ||--o{ provider_settlements : requests
  audit_logs }o..o| users : "actor (no FK, append-only)"
  audit_logs }o..o| merchants : "merchant_id (no FK)"
```

| Table | Notes |
|---|---|
| users | unique `lower(email)`; `user_type` ADMIN or MERCHANT; Argon2 password hash |
| roles, permissions, user_roles, role_permissions | RBAC; seeded by `app.db.seed` (and must be seeded in every environment) |
| sessions | `token_hash` unique, `expires_at`, `revoked_at` |
| login_attempts | drives account lockout (default 5 failures per 15 minutes) |
| merchants | `code` from sequence (MRC100001...), status check PENDING/ACTIVE/SUSPENDED/CLOSED, unique `lower(email)` |
| merchant_profiles | one-to-one contact and address data |
| merchant_users | one user belongs to exactly one merchant (OWNER or STAFF) |
| audit_logs | JSONB before/after/meta; trigger `audit_logs_immutable` rejects UPDATE and DELETE |

## Ledger tables (Sprint 3)

| Table | Notes |
|---|---|
| ledger_accounts | `code` unique; type ASSET/LIABILITY/INCOME/EXPENSE/EQUITY; SYSTEM or MERCHANT owner (one wallet per merchant); `allow_negative` false for merchant wallets |
| ledger_balances | projection: `posted_paise` (normal side) and `reserved_paise`; available = posted - reserved; row-locked on every change |
| ledger_transactions | immutable; unique `idempotency_key` and `request_hash`; `reverses_transaction_id` unique (a transaction is reversed at most once) |
| ledger_entries | immutable; DEBIT/CREDIT, `amount_paise` > 0, `balance_after_paise` stored per line |
| ledger_holds | ACTIVE, COMMITTED or RELEASED reservations with their own idempotency key |

Database-level guarantees (migration `ledger_core`): UPDATE/DELETE on transactions and entries is rejected; every transaction must have at least two entries and equal debits and credits (deferred constraint triggers); a non-negative account can never have `posted - reserved < 0`.

Audit rows deliberately have no foreign keys, so history survives any later cleanup of referenced rows.
`TRUNCATE` bypasses the row-level trigger; restrict that privilege for the application database role in AWS.

## KYC and funding tables (Sprint 4)

| Table | Notes |
|---|---|
| kyc_cases | Merchant-scoped, versioned DRAFT/PENDING/APPROVED/REJECTED submissions; PAN ciphertext and last four only; consent version, time and IP; reviewer and decision reason |
| kyc_evidence | Private object key, type, detected MIME type, size and SHA-256; database limits files to 10 MiB |
| funding_requests | Integer-paise requests keyed by unique UTR; records maker, matching/review actors and the unique ledger transaction |
| bank_statement_imports | Importer, sanitized filename, digest and row count |
| bank_statement_lines | Parsed ISO date, integer-paise amount, unique UTR and matching lifecycle; duplicate UTRs across imports are rejected |

Funding approval, its ledger posting, the matched statement line state, and the audit row commit in the same database transaction. Raw statement files are not retained; parsed line data and import digest are.

## BBPS and money operations (Sprints 5–6)

| Table | Notes |
|---|---|
| bbps_bill_fetches | Merchant-scoped quote with HMAC of customer reference (no raw reference), expiry and single-use marker |
| bbps_payments | Provider-neutral payment state, amount and commission snapshot, idempotency key, hold and resulting ledger transaction |
| bbps_webhook_events | Unique event IDs and payload digests prevent callback replay; raw callback bodies are not retained |
| biller_commission_rates | Per-biller integer basis points; new rates affect only new payments |
| refund_requests | One full refund request per payment; provider outcome, checker, and compensating ledger transaction |
| bbps_disputes | One tracking-only case per payment; review state does not touch the ledger |
| reconciliation_runs / reconciliation_lines | Normalized provider statement digest, matched rows and stored exception results; imports do not change balances |
| provider_settlements | Idempotent request, checker, bank UTR and unique ledger posting |

Payment and settlement balances change only through `app/modules/ledger/service.py`. Raw provider statement files and customer references are not persisted.
