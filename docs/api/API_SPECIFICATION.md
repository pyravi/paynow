# API specification (v1)

Machine-readable spec: [`openapi.json`](openapi.json) (regenerate: `python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2))"` from `backend/`).
Interactive docs at `/docs` in development.

Auth: session cookie (browser) or `Authorization: Bearer <token>`. Cookie-authenticated writes need `X-Requested-With: bbps-web`.
Errors: `{ "error": { "code": "...", "message": "..." } }`; validation errors use FastAPI's `detail` array (422).

| Method | Path | Permission | Purpose |
|---|---|---|---|
| POST | /api/v1/auth/login | public | Admin email/password sign-in, sets session cookie; merchant passwords are rejected |
| POST | /api/v1/auth/logout | signed in | Revoke session |
| GET | /api/v1/auth/me | signed in | Current user, roles, permissions, merchant id |
| GET | /api/v1/admin/merchants | merchants:read | Search (`q`, `status`, `page`, `page_size`) |
| GET | /api/v1/admin/merchants/stats | merchants:read | Counts by status |
| POST | /api/v1/admin/merchants | merchants:create | Register merchant and owner login (starts PENDING) |
| PATCH | /api/v1/admin/merchants/{id} | merchants:update | Edit details |
| POST | /api/v1/admin/merchants/{id}/status | merchants:status | Activate, suspend or close (reason required for suspend/close) |
| GET | /api/v1/auth/config | public | Captcha and OTP settings the login screen needs (never secrets) |
| POST | /api/v1/auth/otp/request, /otp/verify | public + captcha | Merchant mobile OTP sign-in |
| GET | /api/v1/merchant/ledger/balance | ledger:read_own | Own posted, reserved and available balance (integer paise) |
| GET | /api/v1/merchant/ledger/statement | ledger:read_own | Own entries with running balance; no account id is accepted |
| GET | /api/v1/admin/ledger/accounts | ledger:read | System and merchant accounts with balances |
| GET | /api/v1/admin/ledger/transactions, /transactions/{id} | ledger:read | Postings with their entries |
| GET | /api/v1/admin/ledger/integrity | ledger:read | Debits = credits, and stored balances = recomputed from entries |
| GET | /api/v1/admin/audit-logs | audit:read | Filter by `entity_type`, `action`, `merchant_id` |
| GET | /api/v1/merchants/{id} | merchants:read or own merchant | Tenant-scoped read |
| GET/PATCH | /api/v1/merchant/profile | profile:read_own / profile:update_own | Own contact and address |
| GET/POST | /api/v1/merchant/kyc | kyc:read_own / kyc:submit_own | Read current KYC case or save an encrypted-PAN draft |
| POST | /api/v1/merchant/kyc/{id}/evidence | kyc:submit_own | Upload private PDF/JPEG/PNG evidence (10 MiB max) |
| POST | /api/v1/merchant/kyc/{id}/submit | kyc:submit_own | Record consent and submit required PAN/business evidence |
| GET | /api/v1/admin/merchants/{id}/kyc | kyc:review | Read the latest KYC case from the merchant detail screen |
| POST | /api/v1/admin/merchants/{id}/kyc | kyc:submit_for_merchant (Super Admin, Ops Maker) | Create/update an encrypted-PAN draft on behalf of a merchant |
| POST | /api/v1/admin/merchants/{id}/kyc/{case_id}/evidence | kyc:submit_for_merchant (Super Admin, Ops Maker) | Upload private KYC evidence for a merchant |
| POST | /api/v1/admin/merchants/{id}/kyc/{case_id}/submit | kyc:submit_for_merchant (Super Admin, Ops Maker) | Attest merchant consent and submit the KYC case for review |
| GET | /api/v1/admin/kyc/cases | kyc:review | List KYC cases |
| POST | /api/v1/admin/kyc/cases/{id}/review | kyc:review | Approve or reject a pending case with an optional merchant-visible note |
| POST | /api/v1/admin/kyc/cases/{id}/comment | kyc:review | Send a review comment to the merchant without changing case status |
| GET | /api/v1/admin/kyc/evidence/{id} | kyc:review | Download evidence as an attachment |
| POST/GET | /api/v1/merchant/funding-requests | funding:request_own / funding:read_own | Create a transfer request and view own history |
| POST | /api/v1/merchant/funding-requests/{id}/evidence | funding:request_own | Upload one private payment receipt (PDF/JPEG/PNG, 10 MiB max) |
| GET | /api/v1/admin/funding/requests | funding:read | List requests |
| GET | /api/v1/admin/funding/requests/{id}/evidence | funding:read | Audited download of the merchant's payment receipt |
| POST | /api/v1/admin/funding/statement-imports | funding:import | Import UTF-8 CSV: `transaction_date,amount,utr,description` |
| GET | /api/v1/admin/funding/statement-lines | funding:read | List bank lines by reconciliation status |
| POST | /api/v1/admin/funding/matches | funding:match | Match a pending request with uploaded evidence by exact UTR and amount |
| POST | /api/v1/admin/funding/requests/{id}/approve or `/reject` | funding:review | Checker decision; approval requires approved KYC and a different operator from the importer/matcher |
| POST/GET | /api/v1/merchant/payouts | payouts:request_own / payouts:read_own | Request a wallet payout and view own history; requests reserve available balance |
| GET | /api/v1/admin/payouts | payouts:read | List merchant payout requests |
| GET | /api/v1/admin/payouts/{id}/beneficiary | payouts:beneficiary | Audited reveal of encrypted bank account details; response is not cacheable |
| POST | /api/v1/admin/payouts/{id}/approve or `/reject` | payouts:review | Approve a manual transfer or reject a pending request (rejection releases the hold) |
| POST | /api/v1/admin/payouts/{id}/paid | payouts:confirm | Record a completed off-portal transfer with unique bank UTR; a different admin must confirm and the ledger then debits the wallet |
| GET | /api/v1/merchant/bbps/categories, `/billers` | bbps:read_own | Mock biller catalog and categories |
| POST | /api/v1/merchant/bbps/bill-fetches | bbps:pay_own | Fetch a merchant-scoped, expiring bill quote |
| POST/GET | /api/v1/merchant/bbps/payments | bbps:pay_own / bbps:read_own | Initiate an idempotent payment and list own payment history |
| POST | /api/v1/merchant/bbps/payments/{id}/inquire | bbps:read_own | Resolve an uncertain payment; no payment retry |
| POST | /api/v1/provider/webhooks/mock | Signed `X-BBPS-Signature` | Development mock callback; duplicate event IDs are idempotent |
| PUT/GET | /api/v1/admin/commissions/rates/{biller_code} | commissions:manage / commissions:read | Configure or list per-biller basis-point rates; initial rate is 0 |
| GET | /api/v1/admin/bbps/billers | bbps:read | List supported billers and availability |
| PATCH | /api/v1/admin/bbps/billers/{code} | bbps:biller_manage | Enable or disable a supported biller |
| GET/PUT | /api/v1/admin/providers/config | providers:read / providers:manage | Read or set mock/disabled mode; no secrets or live provider configuration |
| GET | /api/v1/admin/access/roles, `/permissions`, `/users` | access:manage | List current roles, permission catalog and admin users |
| PUT | /api/v1/admin/access/roles/{id}/permissions, `/users/{id}/roles` | access:manage | Change existing role grants and admin user role assignments; Super Admin is protected |
| GET | /api/v1/admin/reports/operations | reports:read | Date-bounded summary of payments, refunds, disputes, settlements and reconciliation |
| GET | /api/v1/admin/reports/operations/export | reports:read | Download the same date-bounded operational summary as CSV |
| GET | /api/v1/merchant/commissions | commissions:read_own | Own payment commission history |
| POST | /api/v1/merchant/bbps/payments/{id}/refund-requests | refunds:request_own | Request a full refund for a successful payment |
| POST | /api/v1/admin/refunds/{id}/approve, `/reject`, `/inquire` | refunds:review | Checker decision; only confirmed provider refund reverses the original ledger transaction |
| POST/GET | /api/v1/merchant/disputes | disputes:open_own / disputes:read_own | Open and list own tracking-only cases |
| GET/POST | /api/v1/admin/disputes | disputes:read / disputes:review | Review disputes without changing balances |
| POST/GET | /api/v1/admin/reconciliation/imports, `/runs` | reconciliation:import / reconciliation:read | Import normalized provider CSV and list comparison runs |
| GET | /api/v1/admin/reconciliation/runs/{id}/lines | reconciliation:read | View matches and exceptions |
| POST/GET | /api/v1/admin/settlements | settlements:request / settlements:read | Request an idempotent payout record and list requests |
| POST | /api/v1/admin/settlements/{id}/confirm or `/reject` | settlements:review | Different checker records completed payout with bank UTR; confirmation posts via ledger |
| GET | /api/v1/merchant/ledger/statement | ledger:read_own | Own paginated statement with optional inclusive `start_date` / `end_date` filters |
| GET | /api/v1/merchant/ledger/statement/export | ledger:read_own | Download filtered CSV, limited to 10,000 rows |
| GET | /health, /health/ready | public | Liveness; readiness (checks database) |

Merchant status lifecycle: PENDING → ACTIVE or CLOSED; ACTIVE → SUSPENDED or CLOSED; SUSPENDED → ACTIVE or CLOSED; CLOSED is final.

KYC accepts PAN-card, business-proof and address-proof files (PDF/JPEG/PNG, 10 MiB each, at most 10 per case); PAN verification remains manual because no authorized identity provider is configured. Funding receipts are stored in the private evidence store and are required before UTR matching; matching, approved KYC and checker review are still required before wallet credit. Funding CSV rows require an ISO `YYYY-MM-DD` date, positive INR decimal amount with at most two fractional digits, unique 6–35 character UTR, and description (maximum 255 characters). Approved funding posts a debit to `SYS:FUNDING_CLEARING` and a credit to `MERCHANT:{id}` through the ledger service. PAN and payout account numbers are encrypted using keys derived from `APP_SECRET_KEY`; APIs return only PAN last four and payout account last four except the separately permissioned, audited payout-beneficiary reveal.

BBPS is disabled in production until a provider is selected; the mock adapter is development-only. Merchant payouts are not automatically transmitted: an admin performs the bank transfer outside the portal, then a different admin records the completed UTR. Payout requests reserve available wallet funds; rejection releases the reservation and confirmed payment posts the wallet debit. Provider reconciliation CSV headers are `provider_reference,status,amount,transaction_date`; statuses are SUCCESS, FAILED or UNKNOWN. An uncertain BBPS payment keeps its wallet reservation until provider inquiry or a verified callback resolves it. Commission basis, settlement mapping and external payout verification require finance/legal approval before live use. Biller management currently controls the mock catalog; production biller catalogs and credentials require a selected partner integration. Operational reports are read-only and limited to 366 days per request.
