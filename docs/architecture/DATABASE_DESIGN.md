# Database design (Sprint 1)

PostgreSQL, UUID primary keys, timestamptz, explicit constraints, migrations only through Alembic.
Money will be stored as integer paise (no money tables yet).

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
