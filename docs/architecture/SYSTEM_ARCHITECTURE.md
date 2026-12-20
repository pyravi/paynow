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

- Each database phase commits with its audit row; provider workflows persist the initial uncertain state before making an external call, then record the confirmed outcome in a separate phase.
- Domain errors (`NotFound`, `Conflict`, `Forbidden`, ...) map to `{ "error": { "code", "message" } }`.
- `app/modules/<name>` boundaries: identity, merchants, audit, KYC, funding, ledger, BBPS, commissions, settlements,
  reconciliation and disputes are implemented. Notifications and workers remain placeholders. A module does not write
  another module's tables; cross-module writes go through that module's service (for example, disputes delegates payment
  lifecycle changes to BBPS, and BBPS posts balances through the ledger service).

## Auth and authorization

Opaque session token in an httpOnly, SameSite=Lax cookie; only its SHA-256 hash is stored. Permissions come from roles.
Routes declare required permissions (`require_permissions`). Merchant data is scoped to the caller's merchant
(`get_for_principal`); another tenant's record answers 404 to avoid revealing existence.

## BBPS and money operations (Sprints 5–6)

The only available provider is a local mock. Payments reserve merchant funds before the adapter call; success commits the
hold, definite failure releases it, and timeout/unknown keeps funds reserved until inquiry or a signed callback resolves
the outcome. No automatic retry is issued for an uncertain payment.

Commissions are snapshotted per payment using a configurable per-biller rate that starts at zero. Refunds reverse the full
original ledger posting only after provider-confirmed refund success and checker review. Disputes are tracking-only.
Reconciliation imports compare normalized statements without changing ledger balances. Settlement confirmation records an
externally completed payout and posts through the ledger service.

## Planned (not built)

Real BBPS partner integration, provider-specific production webhook verification, workers on SQS and AWS Terraform.
Redis, Kafka and Kubernetes only when measurements justify them.
