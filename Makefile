.PHONY: up down migrate seed test lint logs reset

up:        ## build and start everything, then migrate and seed
	docker compose up --build -d
	docker compose exec backend alembic upgrade head
	docker compose exec backend python -m app.db.bootstrap
	docker compose exec backend python -m app.db.seed

down:
	docker compose down

migrate:
	docker compose exec backend alembic upgrade head

seed:
	docker compose exec backend python -m app.db.seed

test:
	docker compose exec backend pytest

lint:
	docker compose exec backend sh -c "ruff check . && ruff format --check . && mypy app"
	cd apps/web && npm run lint && npm run typecheck

logs:
	docker compose logs -f

reset:     ## DESTROYS local database data
	docker compose down -v
