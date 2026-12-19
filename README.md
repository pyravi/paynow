# BBPS Merchant Management & Payment Platform

Modular monolith: **FastAPI + PostgreSQL** backend and one **Next.js** app with separate `/merchant` and `/admin` areas.
This is a financial application: correctness, security and auditability come before speed.

**Status: Sprint 1 (foundation) complete.** No money moves yet. Funding, ledger, KYC and BBPS arrive in later sprints
(see [docs/IMPLEMENTATION_BACKLOG.md](docs/IMPLEMENTATION_BACKLOG.md)).

## What works in Sprint 1

- Password sign-in with server-side sessions (httpOnly cookie, hashed tokens, lockout after repeated failures)
- RBAC enforced on the backend (roles, permissions) and mirrored in the UI
- Maker-checker split: ops makers register/edit merchants; ops checkers activate/suspend/close them
- Merchant registration, edit, search, status lifecycle, tenant-isolated self-service profile
- Append-only audit log (database trigger blocks UPDATE/DELETE) for sign-ins and admin actions
- Alembic migrations, seed data, 27 automated tests, lint and strict type checking, CI workflow

## Quick start (Docker)

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
```

Open <http://localhost:3000>. API docs: <http://localhost:8000/docs> (development only).
`make up` does the three steps above. Other commands: `make test`, `make lint`, `make logs`, `make down`.

### Development logins (password: `Admin-Dev-Pass-123!`, set by `SEED_ADMIN_PASSWORD`)

| Email | Role | Can do |
|---|---|---|
| admin@bbps.example.com | Super Admin | everything in Sprint 1 |
| maker@bbps.example.com | Ops Maker | register and edit merchants |
| checker@bbps.example.com | Ops Checker | change merchant status, view audit logs |
| owner1@demo-merchant.example.com | Merchant Owner | own profile only |

These exist only in development. The seed command refuses to run when `APP_ENV=production`.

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
[Security design](docs/architecture/SECURITY_DESIGN.md) ·
[API](docs/api/API_SPECIFICATION.md) ·
[Compliance assumptions](docs/COMPLIANCE_ASSUMPTIONS.md) ·
[Backlog](docs/IMPLEMENTATION_BACKLOG.md) ·
[ADRs](docs/adr/)
