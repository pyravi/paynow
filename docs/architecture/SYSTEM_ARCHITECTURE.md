# System architecture

## Shape

```
Browser ──► Next.js (web)  ──/api/v1/* rewrite──►  FastAPI (backend)  ──►  PostgreSQL
            /merchant /admin                         modules + services
```

The browser only talks to the web origin. Next.js rewrites `/api/v1/*` to the backend, so the session cookie is
first-party and CORS is unnecessary. `BACKEND_URL` is baked in at build time.

## Backend layers

`api` (thin routes, validation, dependencies) → `service` (business rules, transaction owner) → `repository` (queries) → models.

- Services commit once per operation, together with their audit row, so a failure rolls back both.
- Domain errors (`NotFound`, `Conflict`, `Forbidden`, ...) map to `{ "error": { "code", "message" } }`.
- `app/modules/<name>` boundaries: identity, merchants, audit (built); kyc, funding, ledger, bbps, commissions,
  settlements, reconciliation, disputes, notifications, workers (placeholders). A module never writes another module's tables.
  Cross-module calls go through the other module's service (for example merchants calls `identity.create_user`).

## Auth and authorization

Opaque session token in an httpOnly, SameSite=Lax cookie; only its SHA-256 hash is stored. Permissions come from roles.
Routes declare required permissions (`require_permissions`). Merchant data is scoped to the caller's merchant
(`get_for_principal`); another tenant's record answers 404 to avoid revealing existence.

## Planned (not built)

Ledger service with reservations/commits/releases, funding maker-checker, BBPS provider adapter with mock, workers on SQS,
reconciliation, AWS Terraform. Redis, Kafka and Kubernetes only when measurements justify them.
