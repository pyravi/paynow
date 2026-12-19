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

Audit rows deliberately have no foreign keys, so history survives any later cleanup of referenced rows.
`TRUNCATE` bypasses the row-level trigger; restrict that privilege for the application database role in AWS.
