PYTHON := uv run --locked python

.PHONY: setup dev demo lint format typecheck test test-integration test-e2e benchmark evaluate evaluate-continuity build up down logs doctor
setup:
	uv sync --locked
	npm --prefix apps/frontend ci

dev:
	$(PYTHON) -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir apps --reload-dir agents --reload-dir graph --reload-dir memory

demo:
	docker compose --profile demo up --build -d

lint:
	uv run --locked ruff check .
	npm --prefix apps/frontend run lint

format:
	uv run --locked ruff format .

typecheck:
	npm --prefix apps/frontend run typecheck

test:
	$(PYTHON) -m pytest -q

test-integration:
	$(PYTHON) -m pytest -q tests/test_ingestion_and_bible.py tests/test_mcp_servers.py tests/test_m5_persistence_and_api.py

test-e2e:
	$(PYTHON) -m pytest -q tests/test_demo_acceptance.py

benchmark:
	uv run --locked novelwriter benchmark

evaluate:
	$(PYTHON) -m evaluation.quality retrieval

evaluate-continuity:
	$(PYTHON) -m evaluation.quality continuity

build:
	npm --prefix apps/frontend run build

up:
	docker compose --profile demo up -d

down:
	docker compose --profile demo down

logs:
	docker compose --profile demo logs

doctor:
	uv run --locked novelwriter doctor
