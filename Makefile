.PHONY: setup backend-install frontend-install seed seed-reset api web test lint build build-static export-static ecb official backfill

setup: backend-install frontend-install

backend-install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

frontend-install:
	cd frontend && npm install

seed:
	cd backend && .venv/bin/python -m app.seed

seed-reset:
	cd backend && .venv/bin/python -m app.seed --reset

api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

web:
	cd frontend && npm run dev

test:
	cd backend && .venv/bin/pytest -q

lint:
	cd backend && .venv/bin/ruff check .

build:
	cd frontend && npm run build

export-static:
	cd backend && .venv/bin/python -m app.jobs.export_static --out ../frontend/public/data

build-static: export-static
	cd frontend && VITE_STATIC_MODE=true npm run build

ecb:
	cd backend && .venv/bin/python -m app.jobs.daily --source ecb

official:
	cd backend && .venv/bin/python -m app.jobs.daily --source official

backfill:
	cd backend && .venv/bin/python -m app.jobs.daily --source official --since 2001-01-01
