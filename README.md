# BBPS Merchant Management & Payment Platform

Modular monolith: **FastAPI + PostgreSQL** backend and one **Next.js** app with separate `/merchant` and `/admin` areas.
This is a financial application: correctness, security and auditability come before speed.

**Status: Sprints 1–6 and the admin operations console are implemented.** BBPS is mock-only; real provider access and accounting mappings remain production gates
(see [docs/IMPLEMENTATION_BACKLOG.md](docs/IMPLEMENTATION_BACKLOG.md) and [docs/COMPLIANCE_ASSUMPTIONS.md](docs/COMPLIANCE_ASSUMPTIONS.md)).

## What works

- Merchant sign-in by mobile OTP; admin sign-in by email and password
- Captcha on sign-in and OTP requests (Cloudflare Turnstile, hCaptcha or reCAPTCHA; mock for development)
- Server-side sessions (httpOnly cookie, hashed tokens), per-account and per-IP limits, OTP attempt/resend limits
- PostgreSQL double-entry ledger: integer paise, immutable postings, idempotency keys, reservations (holds), reversals, database-enforced balance rules; merchant wallet statement and admin ledger explorer with an integrity check
- Merchant owners are created without any operator-chosen password
- RBAC enforced on the backend (roles, permissions) and mirrored in the UI
- Maker-checker split: ops makers register/edit merchants; ops checkers activate/suspend/close them
- Merchant registration, edit, search, status lifecycle, tenant-isolated self-service profile
- Versioned KYC with encrypted PAN and private evidence storage; maker-checker funding with exact bank statement matching
- Provider-neutral BBPS mock: biller discovery, bill fetch/payment, holds, status inquiry and signed callbacks
- Merchant funding receipts with bank-statement verification, plus wallet payout requests with reserved balances and audited checker confirmation
- Per-biller commission snapshots, full checker-approved refunds, tracking-only disputes, reconciliation exceptions and provider settlement ledger postings
- Admin biller availability, audited role/permission management, safe mock/disabled provider controls, and operational summary reports with CSV export
- Merchant ledger statement date filters and bounded CSV export
- Append-only audit log (database trigger blocks UPDATE/DELETE) for sign-ins and admin actions
- Alembic migrations, seed data, automated tests, lint and strict type checking, CI workflow

## Quick start (Docker)

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.bootstrap
docker compose exec backend python -m app.db.seed
```

Open <http://localhost:3000>. API docs: <http://localhost:8000/docs> (development only).
`make up` does the four steps above. Other commands: `make test`, `make lint`, `make logs`, `make down`.

## Development and Git commands

Start the local development stack:

```bash
./start.sh
```

Run checks:

```bash
make test
make lint
```

Review and push your changes. Stage only the files you intend to commit:

```bash
git status --short
git add <file-or-directory>
git diff --cached
git commit -m "Describe the change"
git push origin <branch-name>
```

For a new branch, use `git push -u origin <branch-name>` once; later pushes can use `git push`.

### Signing in during development

Admin password for seeded users: `Admin-Dev-Pass-123!` (`SEED_ADMIN_PASSWORD`). Seed users exist only in development.

| Who | How to sign in |
|---|---|
| admin@bbps.example.com (Super Admin), maker@..., checker@... | **Admin portal** at `/cms/login`: email + password, tick the dev captcha box. |
| Merchant owners: mobile 9876500001, 9876500002, 9876500003 (owner1..3@demo-merchant.example.com) | **Merchant portal** at `/login`: enter the mobile and tick the captcha box. With `OTP_DEV_ECHO=true` the code is shown on screen (no SMS provider is connected yet). |

Merchant owners sign in by mobile OTP at `/login`; admin email/password sign-in is separate at `/cms/login`.
Payouts are manual bank transfers: approval authorizes an off-portal transfer, and a different admin records its UTR
before the wallet is debited. PAN KYC remains a manual review; no external PAN, bank-verification, or payout provider
is configured.

## Running without Docker

After setting up the local dependencies and starting PostgreSQL, run `./start.sh` from the repository root. It creates
`backend/.env` from the example when needed, applies migrations and seed data, and starts both development servers.
Press Ctrl+C to stop them.

```bash
# Backend (Python 3.12+, PostgreSQL 16+ running locally)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # adjust DATABASE_URL
alembic upgrade head && python -m app.db.seed
uvicorn app.main:app --reload --port 8000

# Frontend
cd apps/web
npm ci
BACKEND_URL=http://localhost:8000 npm run dev
```

## Quality checks

```bash
cd backend && ruff check . && ruff format --check . && mypy app && pytest
cd apps/web && npm run lint && npm run typecheck && npm run build
```

Backend tests need a PostgreSQL database (`TEST_DATABASE_URL`, default `.../bbps_test`). They build the schema from the
Alembic migrations, so migrations are tested too.

`BBPS_PROVIDER=mock` is for development only. Set it to `disabled` in production until a real partner adapter is selected
and verified. Finance/legal must approve ledger mappings, commission basis and payout controls before live use.

## Repository layout

```
apps/web/        Next.js app (merchant + admin areas)
backend/         FastAPI modular monolith (app/modules/<module>), Alembic migrations, tests
docs/            architecture, database, security, API, backlog, ADRs
infrastructure/  Docker init scripts, Terraform (planned)
```

## Documentation

[Requirements](docs/PROJECT_REQUIREMENTS.md) ·
[System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) ·
[Database design](docs/architecture/DATABASE_DESIGN.md) ·
[Fund flow and ledger](docs/architecture/FUND_FLOW_AND_LEDGER.md) ·
[Security design](docs/architecture/SECURITY_DESIGN.md) ·
[API](docs/api/API_SPECIFICATION.md) ·
[Compliance assumptions](docs/COMPLIANCE_ASSUMPTIONS.md) ·
[Backlog](docs/IMPLEMENTATION_BACKLOG.md) ·
[ADRs](docs/adr/)
