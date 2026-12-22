# MaziwaLog - the commands that matter, for both stacks.
#
# `make help` lists everything. The same targets are what CONTRIBUTING.md and
# CI refer to, so a change here is a change to the documented workflow.
#
# Layout: backend/ is a Django service (MySQL/TiDB only - there is no SQLite
# fallback), frontend/ is a Vite SPA that builds into backend/spa so the one
# Render service can serve it.

.DEFAULT_GOAL := help
SHELL := /bin/bash

BACKEND  := backend
FRONTEND := frontend
VENV     := $(BACKEND)/venv
PY       := $(VENV)/bin/python
PIP      := $(VENV)/bin/pip
RUFF     := $(VENV)/bin/ruff
NPM      := npm --prefix $(FRONTEND)

.PHONY: help install install-backend install-frontend test test-backend \
        test-frontend lint lint-backend lint-frontend build check migrate \
        run-backend run-frontend run clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| sort \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ── Setup ────────────────────────────────────────────────────────────────

install: install-backend install-frontend ## Set up both stacks

install-backend: ## Create the venv and install Python dependencies
	@test -d $(VENV) || python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	## requirements-dev.txt pulls in requirements.txt, so this is one set.
	$(PIP) install -r $(BACKEND)/requirements-dev.txt
	@echo "Backend ready. Copy $(BACKEND)/.env.example to $(BACKEND)/.env and fill it in."

install-frontend: ## Install Node dependencies
	$(NPM) ci

# ── Quality gates ────────────────────────────────────────────────────────

test: test-backend test-frontend ## Run both test suites

test-backend: ## Run the Django suite (needs a reachable MySQL/TiDB)
	cd $(BACKEND) && $(PY) manage.py test myapp --settings=maziwalog.settings_test

test-frontend: ## Run the Vitest suite
	$(NPM) run test:ci

lint: lint-backend lint-frontend ## Lint both stacks

lint-backend: ## Ruff over the Django code
	$(RUFF) check $(BACKEND)

lint-frontend: ## oxlint over the SPA
	$(NPM) run lint

# ── Build & checks ───────────────────────────────────────────────────────

build: ## Build the SPA into backend/spa (what Render runs)
	$(NPM) run build
	@test -f $(BACKEND)/spa/index.html || \
		(echo "build did not produce backend/spa/index.html" && exit 1)
	@test -f $(BACKEND)/spa/sw.js || \
		(echo "build did not produce backend/spa/sw.js (the offline shell)" && exit 1)

check: ## Django system checks with production settings
	cd $(BACKEND) && $(PY) manage.py check --deploy

migrate: ## Apply database migrations
	cd $(BACKEND) && $(PY) manage.py migrate --noinput

# ── Run ──────────────────────────────────────────────────────────────────

run-backend: ## Django dev server on :8000
	cd $(BACKEND) && $(PY) manage.py runserver

run-frontend: ## Vite dev server on :5173
	$(NPM) run dev

run: ## Both dev servers (two terminals recommended)
	@make -s run-backend & make -s run-frontend

# ── Housekeeping ─────────────────────────────────────────────────────────

clean: ## Remove build and cache artefacts (never touches .env or the venv)
	rm -rf $(FRONTEND)/dist $(BACKEND)/spa $(BACKEND)/staticfiles
	find $(BACKEND) -name '__pycache__' -type d -prune -exec rm -rf {} +
	find $(BACKEND) -name '.pytest_cache' -type d -prune -exec rm -rf {} +
