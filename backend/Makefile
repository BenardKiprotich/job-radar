.PHONY: install up down backup migrate seed demo demo-clear run run-lan scan test lint format typecheck docs

install:
	uv sync

# The database is the `db` service of ../docker-compose.yml (PostgreSQL 16; database and user
# "jobradar"). To use your own PostgreSQL instead, set JOBRADAR_DATABASE_URL in .env.
COMPOSE = docker compose -f ../docker-compose.yml

up:
	$(COMPOSE) up -d db

down:
	$(COMPOSE) stop db

# Dumps the database (custom format, restorable with pg_restore) into BACKUP_DIR.
# Run it whenever you like; there is no scheduler. Restore with:
#   docker compose -f ../docker-compose.yml exec -T db pg_restore -U jobradar -d jobradar --clean --if-exists < FILE
BACKUP_DIR ?= $(HOME)/db-backups
backup:
	mkdir -p $(BACKUP_DIR)
	$(COMPOSE) exec -T db pg_dump -U jobradar -Fc jobradar > $(BACKUP_DIR)/job_radar-$$(date +%Y%m%d-%H%M%S).dump
	@ls -lh $(BACKUP_DIR) | tail -3

migrate:
	uv run alembic upgrade head

seed:
	uv run python scripts/seed_employers.py

# Made-up sample data to explore the app without scanning; `make demo-clear` removes it.
demo:
	uv run python scripts/seed_demo.py

demo-clear:
	uv run python scripts/seed_demo.py --clear

run:
	uv run uvicorn --factory job_radar.main:create_app --reload

# Same, but reachable from other devices on your network (e.g. your phone). Anyone on that
# network can open the API, so use it on a network you trust, and consider JOBRADAR_API_KEY.
run-lan:
	JOBRADAR_CORS_ALLOW_LAN=true uv run uvicorn --factory job_radar.main:create_app --reload --host 0.0.0.0

# Run one ingestion scan now (all active employers). Use `make scan EMPLOYER=slug` for one.
scan:
	uv run python -m job_radar.cli ingest $(if $(EMPLOYER),--employer $(EMPLOYER),)

# Tests use their own jobradar_test database on the same server, never job_radar. The URL is
# derived from JOBRADAR_DATABASE_URL in .env unless JOBRADAR_TEST_DATABASE_URL is already set.
test:
	JOBRADAR_TEST_DATABASE_URL="$${JOBRADAR_TEST_DATABASE_URL:-$$(grep '^JOBRADAR_DATABASE_URL=' .env | cut -d= -f2- | sed 's#/[^/]*$$#/jobradar_test#')}" uv run pytest

lint:
	uv run ruff check . && uv run ruff format --check .

format:
	uv run ruff format .

typecheck:
	uv run mypy

# Regenerates docs/openapi.json and docs/API_ENDPOINTS.md from the live app schema.
docs:
	uv run python scripts/export_openapi.py
	uv run python scripts/generate_api_docs.py
