# Project-specific make targets. Owned by the project.
# The Python services (edge, central/api) use uv; their checks run here and in .github/workflows/python.yml,
# while make check covers the TypeScript side.

.PHONY: up db-ready prod web-start down status logs reset developer dev-up edge-install test-edge test-web-db edge-dev models central-install test-central e2e-db e2e-no-db

COMPOSE = docker compose -f deploy/docker-compose.dev.yml
# The edge venv's python (uv sync makes it), for tools/dev.py when uv is not on PATH.
EDGE_PY = $(firstword $(wildcard edge/.venv/Scripts/python.exe edge/.venv/bin/python) python3)
# The edge's processing service (FastAPI); the web app forwards the /api routes it does not answer to it.
EDGE_PROCESS_PORT ?= 8011
# The address people open is the web app's; 8000 is taken on the dev laptop.
WEB_PORT = 8010
STACK = $(EDGE_PY) -u tools/stack.py --web-port $(WEB_PORT) --edge-port $(EDGE_PROCESS_PORT) --edge-python $(EDGE_PY)

DEV_TARGETS += edge-dev

# A laptop also needs the edge and its models; CI (CI=true) installs only the TypeScript side here.
ifndef CI
setup: edge-install models
endif

up: ## Build the web app, start it with edge + local Postgres in the background, then print the address; DEV=1 runs next dev instead (make dev: foreground, live reload)
	@$(STACK) up --make $(MAKE) --target $(if $(DEV),dev,prod)

# Start Postgres once, before edge-dev and web-start run side by side: web-start's $(shell ... url)
# swallows a failure and would start the web app with an empty DATABASE_URL (500 "invalid config").
db-ready: ## Start the local Postgres (migrate, seed) and stop here if it fails
	@$(EDGE_PY) tools/dev.py url >/dev/null
dev: db-ready

prod: web-build db-ready ## Build the web app, then run it (next start) with the edge's processing service, like production
	@$(MAKE) --no-print-directory -j 2 edge-dev web-start

web-start: ## Serve the production build on WEB_PORT (make web-build first)
	@test -n "$$DATABASE_URL" || { echo "DATABASE_URL kosong: Postgres lokal gagal disiapkan (coba make db-ready)" >&2; exit 1; }
	PORT=$(WEB_PORT) APP_ENV="$${APP_ENV:-local}" pnpm --dir apps/web run start

down: ## Stop what make up started, then the local Postgres; the data in .devdata stays
	@$(STACK) down

status: ## Show whether web, edge and the local Postgres are running
	@$(STACK) status

logs: ## Follow the log of make up (Ctrl+C stops following, not the stack)
	@$(STACK) logs

reset: ## Stop everything and delete .devdata (local database, dev face key, QC signatures); asks first
	@$(STACK) reset

dev-up: ## Start the dev Postgres in Docker (CI and Docker users; make edge-dev runs a local one without Docker)
	$(COMPOSE) up -d --wait

edge-install: ## Install the edge (Python, uv)
	cd edge && uv sync

test-edge: ## Edge checks: ruff, mypy, pytest
	cd edge && uv run ruff check . && uv run mypy . && uv run pytest

test-web-db: ## Web data tests on a real Postgres: the edge schema in apps/web/.pgtest (needs make edge-install)
	url="$$($(EDGE_PY) tools/dev.py url --data apps/web/.pgtest)" && DATABASE_URL="$$url" APP_ENV=test pnpm exec vitest run --config vitest.int.config.ts

developer: ## Make the first Developer account at setup (asks Nama, PIN, Ulangi PIN; PIN hidden); DATABASE_URL if set, else the local dev Postgres
	pnpm --dir apps/web exec tsc -b ../../packages/core
	DATABASE_URL="$${DATABASE_URL:-$$($(EDGE_PY) tools/dev.py url)}" APP_ENV="$${APP_ENV:-local}" node apps/web/tools/developer-pertama.mjs

edge-dev: ## Start a local Postgres (pgserver), migrate, seed, then the edge's processing service on EDGE_PROCESS_PORT
	$(EDGE_PY) tools/dev.py --port $(EDGE_PROCESS_PORT)

# The web app reads the edge's Postgres and calls its processing service; tools/dev.py url starts that Postgres if needed.
web-dev web-start: export DATABASE_URL = $(shell $(EDGE_PY) tools/dev.py url)
web-dev web-start: export EDGE_PROCESS_URL = http://127.0.0.1:$(EDGE_PROCESS_PORT)
web-dev web-start: export SPBE_DATA_DIR = $(CURDIR)/.devdata
# The signed-in specs need the edge schema: their own Postgres in e2e/.pgtest, made with the edge's tooling.
# With the edge installed (make edge-install) e2e-db runs first and stops make e2e when it fails; without it
# (the template's CI job) playwright.config.ts leaves those specs out. E2E_DB= forces that second mode.
E2E_DB ?= $(if $(wildcard edge/.venv/bin/python edge/.venv/Scripts/python.exe),1)
ifeq ($(E2E_DB),1)
e2e: e2e-db
e2e: export DATABASE_URL = $(shell $(EDGE_PY) tools/dev.py url --data e2e/.pgtest)
e2e: export E2E_DB = 1
else
e2e: e2e-no-db
endif

e2e-db: ## Prepare the e2e Postgres in e2e/.pgtest (needs make edge-install)
	$(EDGE_PY) tools/dev.py url --data e2e/.pgtest

e2e-no-db:
	@echo "e2e: the specs that sign in (DB_SPECS in playwright.config.ts) are not run: no edge tooling for their database (make edge-install)"

models: ## Download the ONNX models (YuNet, SFace, MiniFASNet) into edge/models
	uv run --project edge python tools/models.py
	# torch pinned: 2.16 refuses the legacy (pre-zip) .pth weights with weights_only=True (v0.1.7 release run)
	uv run --no-project --python 3.11 --with torch==2.15.0 --with onnx --with onnxruntime --with numpy python tools/face/export_minifasnet.py

central-install: ## Install the central api (Python, uv)
	cd central/api && uv sync

test-central: ## Central api checks: ruff, mypy, pytest
	cd central/api && uv run ruff check . && uv run mypy && uv run pytest
