# Project requirements (summary)

Production-oriented BBPS Merchant Management & Payment Platform for 10,000–50,000 merchants in year one.

## Confirmed decisions

| Topic | Decision |
|---|---|
| BBPS provider | Not selected. Provider-neutral adapter + mock provider; no invented production endpoints |
| Cloud | AWS (ECS Fargate, RDS PostgreSQL, S3, SQS, Secrets Manager, KMS, CloudWatch) |
| Ledger | Native double-entry in PostgreSQL; Blnk optional later behind a ledger interface |
| Frontend | One Next.js app: `/merchant/*` and `/admin/*` |
| Backend | Python + FastAPI, SQLAlchemy 2, Alembic |
| Architecture | Modular monolith |
| Commission | Per-biller basis points, admin-configurable, starts at 0; implementation default only, subject to finance approval |
| Refund | Full original-payment reversal only, after provider-confirmed success and independent checker approval |
| Provider settlement | Checker records externally completed payout; debit `SYS:PROVIDER_PAYABLE`, credit `SYS:FUNDING_CLEARING`; pending finance sign-off |
| Disputes | Tracking-only; no ledger hold or balance change; refund is a separate workflow |

## Scope by area

Merchant: registration, mobile OTP auth, PAN/bank verification, prefunding (UPI/NEFT/RTGS, cash only when authorised),
evidence upload, ledger, BBPS biller discovery/bill fetch/payment, status inquiry, refunds, commissions, reports.
Admin: merchant and KYC management, funding maker-checker, bank matching, ledger explorer, BBPS operations,
reconciliation, disputes, roles, provider config, audit, reports.

## Non-negotiable rules

1. Evidence upload alone never credits a balance. Credits are posted once, after independent approval.
2. All balance changes go through the ledger service. Integer paise only. Posted entries are never edited or deleted.
3. A provider timeout is never treated as failure; uncertain payments are never blindly retried.
4. AI never approves, credits, pays, pays out or approves KYC.
5. No secrets, OTPs, full PAN or bank account numbers in logs.
6. No blind retries of uncertain payments or refunds. Reconcile or inquire; only provider-confirmed outcomes settle holds.

## Sprint 1 acceptance criteria and status

| Criterion | Status |
|---|---|
| Starts via Docker Compose | Files written; **not run** in the build environment (no Docker available) |
| Frontend and backend communicate | Verified through the Next.js proxy against a real PostgreSQL |
| Migrations run from a clean database | Verified (upgrade, downgrade, upgrade, `alembic check`) |
| Dev admin can authenticate | Verified |
| Merchant create/update; admin search/view | Verified (tests + live smoke test) |
| Merchant users cannot read other merchants | Verified (tests; cross-tenant read answers 404) |
| Permissions enforced server-side | Verified (tests) |
| Important admin actions audited | Verified (tests) |
| Automated tests pass | Baseline verified previously; run the repository's PostgreSQL-backed test suite for current changes |
| README has setup instructions | Done |
