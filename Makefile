.PHONY: migrate seed test lint format run-backend run-frontend

migrate:
	cd backend && .venv/Scripts/alembic upgrade head

seed:
	cd backend && .venv/Scripts/python ../scripts/seed_config.py ../config/organizations.example.yaml

test:
	cd backend && .venv/Scripts/pytest -v
	cd frontend && npm test

lint:
	cd backend && .venv/Scripts/ruff check app tests

format:
	cd backend && .venv/Scripts/ruff format app tests

run-backend:
	cd backend && .venv/Scripts/uvicorn app.main:app --reload --port 8000

run-frontend:
	cd frontend && npm run dev
