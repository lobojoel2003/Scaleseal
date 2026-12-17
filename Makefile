# Developer shortcuts. Run `make help` for the list.
PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
DB_URL ?= postgresql://scaleseal:scaleseal@localhost:5432/scaleseal
TEST_DB_URL ?= postgresql://scaleseal:scaleseal@localhost:5432/scaleseal_test

.DEFAULT_GOAL := help
.PHONY: help install lint format typecheck test test-unit db demo run docker up down version-check clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Create a virtualenv and install both packages for development
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -e "pipeline[dev]" -e "web[dev]"

lint: ## Ruff lint and format check
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

format: ## Apply ruff fixes and formatting
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

typecheck: ## Mypy for both packages
	cd pipeline && ../$(BIN)/mypy
	cd web && ../$(BIN)/mypy

test-unit: ## Tests that need no database
	$(BIN)/pytest

test: db ## All tests against the PostGIS container
	SCALESEAL_TEST_DATABASE_URL=$(TEST_DB_URL) $(BIN)/pytest

db: ## Start PostGIS (docker compose) and create the test database
	docker compose up -d --wait db
	docker compose exec -T db psql -U scaleseal -d scaleseal -tc "SELECT 1 FROM pg_database WHERE datname = 'scaleseal_test'" | grep -q 1 \
	  || docker compose exec -T db psql -U scaleseal -d scaleseal -c "CREATE DATABASE scaleseal_test"

demo: db ## Migrate and load the fictional demo dataset into the local database
	SCALESEAL_DATABASE_URL=$(DB_URL) $(BIN)/scaleseal migrate
	SCALESEAL_DATABASE_URL=$(DB_URL) $(BIN)/scaleseal demo

run: ## Run the web app with auto-reload on http://localhost:8000
	SCALESEAL_DATABASE_URL=$(DB_URL) $(BIN)/scaleseal-web --reload

docker: ## Build both Docker images with version and build metadata
	docker build --target pipeline -t scaleseal-pipeline:dev \
	  --build-arg VERSION=$$(cat VERSION) --build-arg GIT_SHA=$$(git rev-parse HEAD) .
	docker build --target web -t scaleseal-web:dev \
	  --build-arg VERSION=$$(cat VERSION) --build-arg GIT_SHA=$$(git rev-parse HEAD) .

up: ## Start the whole stack with docker compose
	docker compose up -d --build

down: ## Stop the stack
	docker compose down

version-check: ## Check VERSION, package versions and CHANGELOG agree
	$(PYTHON) scripts/version.py check

clean: ## Remove build and cache files
	rm -rf dist build */dist */build .pytest_cache .mypy_cache .ruff_cache .coverage coverage*.xml
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
