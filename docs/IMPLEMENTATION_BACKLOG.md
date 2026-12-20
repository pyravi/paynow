# Implementation backlog

| Sprint | Theme | Main deliverables |
|---|---|---|
| 1 (done) | Foundation | Monorepo, Docker, auth, RBAC, merchants, audit, tests, CI |
| 2 (done) | Auth hardening | Merchant mobile OTP, captcha, rate limits, no operator-set owner passwords. Open: real SMS provider |
| 3 (done) | Ledger core | Double-entry ledger, immutable postings, idempotency, holds (reserve/commit/release), reversals, balance projection with integrity check, wallet statement and explorer UI. No money-moving HTTP endpoint yet |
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

- Ledger: statement pagination uses the stored per-entry running balance; add date-range filters and CSV export with reports (Sprint 6).
- Ledger: manual adjustments (maker-checker) are not built; they need the Sprint 4 approval machinery.
- Ledger: confirm account mapping (docs/architecture/FUND_FLOW_AND_LEDGER.md) with finance before Sprint 4.
