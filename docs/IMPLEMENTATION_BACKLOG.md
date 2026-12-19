# Implementation backlog

| Sprint | Theme | Main deliverables |
|---|---|---|
| 1 (done) | Foundation | Monorepo, Docker, auth, RBAC, merchants, audit, tests, CI |
| 2 | Auth hardening | Mobile OTP lifecycle (expiry, attempt limits), admin MFA, rate limiting, invite flow replacing operator-set passwords, password change |
| 3 | Ledger core | Double-entry ledger, immutable postings, idempotency, reservations/commits/releases, concurrency tests, balance projections |
| 4 | KYC and funding | KYC records and consent, S3 evidence upload, fund requests, bank statement import, UTR matching, maker-checker credit |
| 5 | BBPS | Provider interface, mock provider, bill fetch/pay, status inquiry, webhooks, retry/inquiry policy, reversals |
| 6 | Money operations | Commissions, refunds and disputes, reconciliation runs and exceptions, settlements |
| 7 | AWS | Terraform modules, ECS Fargate, RDS, S3, SQS, Secrets Manager, KMS, WAF, CloudFront, backups, environments |
| 8+ | Reporting, AI-readiness | Reports, notifications, separate `ai_services` module (suggestions only, human approval) |

## Known follow-ups from Sprint 1

- Run `docker compose up` and `make test` on a machine with Docker (not exercised in the build environment).
- Component and end-to-end browser tests for the web app (only lint, typecheck and build are automated).
- Restrict `TRUNCATE` and DDL privileges for the application database role.
- Consider a session list/revoke-all feature and idle timeout.
- Merchant users of SUSPENDED/CLOSED merchants can still sign in and view their profile. Block financial actions in later sprints.
