# BBPS Merchant Management & Payment Platform

Modular monolith: **FastAPI + PostgreSQL** backend and one **Next.js** app with separate `/merchant` and `/admin` areas.
This is a financial application: correctness, security and auditability come before speed.

**Status: Sprints 1 (foundation), 2 (sign-in security) and 3 (ledger core) complete.** No money moves through any API yet. Funding, KYC and BBPS arrive in later sprints
(see [docs/IMPLEMENTATION_BACKLOG.md](docs/IMPLEMENTATION_BACKLOG.md)).

## What works

- Merchant sign-in by mobile OTP; admin sign-in by email and password
- Captcha on sign-in and OTP requests (Cloudflare Turnstile, hCaptcha or reCAPTCHA; mock for development)
- Server-side sessions (httpOnly cookie, hashed tokens), per-account and per-IP limits, OTP attempt/resend limits
- PostgreSQL double-entry ledger: integer paise, immutable postings, idempotency keys, reservations (holds), reversals, database-enforced balance rules; merchant wallet statement and admin ledger explorer with an integrity check
- Merchant owners are created without any operator-chosen password
- RBAC enforced on the backend (roles, permissions) and mirrored in the UI
- Maker-checker split: ops makers register/edit merchants; ops checkers activate/suspend/close them
- Merchant registration, edit, search, status lifecycle, tenant-isolated self-service profile
- Append-only audit log (database trigger blocks UPDATE/DELETE) for sign-ins and admin actions
- Alembic migrations, seed data, 74 automated tests, lint and strict type checking, CI workflow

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

### Signing in during development

Password for all seeded users: `Admin-Dev-Pass-123!` (`SEED_ADMIN_PASSWORD`). Seed users exist only in development.

| Who | How to sign in |
|---|---|
| admin@bbps.example.com (Super Admin), maker@..., checker@... | **Admin tab**: email + password, tick the dev captcha box. |
| Merchant owners: mobile 9876500001, 9876500002, 9876500003 (owner1..3@demo-merchant.example.com) | **Mobile OTP tab**: enter the mobile, tick the captcha box. With `OTP_DEV_ECHO=true` the code is shown on screen (no SMS provider is connected yet). |

The public landing page is served at `/`. The dedicated CMS sign-in at `/cms/login` accepts only users with the
`SUPER_ADMIN` role; the existing shared sign-in remains at `/login`.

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
