# API specification (v1)

Machine-readable spec: [`openapi.json`](openapi.json) (regenerate: `python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2))"` from `backend/`).
Interactive docs at `/docs` in development.

Auth: session cookie (browser) or `Authorization: Bearer <token>`. Cookie-authenticated writes need `X-Requested-With: bbps-web`.
Errors: `{ "error": { "code": "...", "message": "..." } }`; validation errors use FastAPI's `detail` array (422).

| Method | Path | Permission | Purpose |
|---|---|---|---|
| POST | /api/v1/auth/login | public | Sign in, sets session cookie |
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
| GET | /health, /health/ready | public | Liveness; readiness (checks database) |

Merchant status lifecycle: PENDING → ACTIVE or CLOSED; ACTIVE → SUSPENDED or CLOSED; SUSPENDED → ACTIVE or CLOSED; CLOSED is final.
