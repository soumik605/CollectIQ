# One entry point for everyday commands. Run `make` to list them.

.DEFAULT_GOAL := help
.PHONY: help install db-setup migrate dev lint lint-backend lint-runner lint-frontend \
	test test-backend test-runner test-frontend format

# A globally activated virtualenv (e.g. from pyenv) would make uv print a warning on every call.
unexport VIRTUAL_ENV

PRE_COMMIT := uvx pre-commit@4.7.0

help: ## List the available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  make %-14s %s\n", $$1, $$2}'

install: ## Install all dependencies and the git pre-commit hook
	cd backend && uv sync
	cd runner && npm ci
	cd frontend && npm ci
	$(PRE_COMMIT) install

db-setup: ## Create the app and test databases, then run migrations
	cd backend && uv run python -m scripts.create_databases
	$(MAKE) migrate

migrate: ## Apply database migrations
	cd backend && uv run alembic upgrade head

dev: ## Start backend, runner and frontend together (Ctrl+C stops all)
	./scripts/dev.sh

lint: lint-backend lint-runner lint-frontend ## Run every linter, formatter check and type check

lint-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy

lint-runner:
	cd runner && npm run lint

lint-frontend:
	cd frontend && npm run lint

test: test-backend test-runner test-frontend ## Run every test suite (backend tests need PostgreSQL)

test-backend:
	cd backend && uv run pytest

test-runner:
	cd runner && npm test

test-frontend:
	cd frontend && npm test

format: ## Auto-format and auto-fix all code
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd runner && npm run format
	cd frontend && npm run format
