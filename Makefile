# Targets listed in CLAUDE.md. Keep recipes to `cd x && cmd` so they also run under make on Windows.
COMPOSE = docker compose -f deploy/docker-compose.dev.yml

.PHONY: dev-up edge-install test-edge sim models central-install test-central tablet-install test-tablet

dev-up:
	$(COMPOSE) up -d --wait

edge-install:
	cd edge && uv sync

test-edge:
	cd edge && uv run ruff check . && uv run mypy && uv run pytest

sim:
	uv run --project edge python tools/sim.py run $(S)

models:
	uv run --project edge python tools/models.py
	uv run --no-project --python 3.11 --with torch --with onnx --with onnxruntime --with numpy python tools/face/export_minifasnet.py

central-install:
	cd central/api && uv sync
	cd central/web && pnpm install

test-central:
	cd central/api && uv run ruff check . && uv run mypy && uv run pytest
	cd central/web && pnpm lint && pnpm typecheck && pnpm test
