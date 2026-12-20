# Implementation backlog

| Sprint | Theme | Main deliverables |
|---|---|---|
| 1 (done) | Foundation | Monorepo, Docker, auth, RBAC, merchants, audit, tests, CI |
| 2 (done) | Auth hardening | Merchant mobile OTP, captcha, rate limits, no operator-set owner passwords. Open: real SMS provider |
| 3 (done) | Ledger core | Double-entry ledger, immutable postings, idempotency, holds (reserve/commit/release), reversals, balance projection with integrity check, wallet statement and explorer UI |
| 4 (done) | KYC and funding | Versioned KYC records and consent, private local/S3 evidence storage, fund requests, strict CSV import, exact UTR/amount matching, maker-checker ledger credit |
| 5 (implemented) | BBPS | Provider-neutral adapter, mock billers, bill fetch/pay, inquiry, signed webhooks, timeout-safe status handling and ledger reversals |
| 6 (implemented) | Money operations | Configurable commissions, full checker-approved refunds, tracking-only disputes, reconciliation runs/exceptions, provider settlements and ledger statement CSV/date filters |
| Follow-up (implemented) | Admin operations console | Biller availability and commission management, audited role/permission and admin-role assignment, mock/disabled provider controls, date-filtered operations reports and CSV |
| 7 | AWS | Terraform modules, ECS Fargate, RDS, S3, SQS, Secrets Manager, KMS, WAF, CloudFront, backups, environments |
| 8+ | Advanced reporting, AI-readiness | Additional reports, notifications, separate `ai_services` module (suggestions only, human approval) |

## Known follow-ups from Sprint 1

- Run `docker compose up` and `make test` on a machine with Docker (not exercised in the build environment).
- Component and end-to-end browser tests for the web app (only lint, typecheck and build are automated).
- Restrict `TRUNCATE` and DDL privileges for the application database role.
- Consider a session list/revoke-all feature and idle timeout.
- Merchant users of SUSPENDED/CLOSED merchants can still sign in and view their profile. Financial actions are blocked.

- Ledger: manual adjustments are not built; implement them as a separate, explicitly authorized workflow.
- Finance/compliance sign-off is still required for funding, provider payable, commission and settlement accounting before production use.
- BBPS provider selection and partner certification remain production release gates; the mock adapter is development-only.
