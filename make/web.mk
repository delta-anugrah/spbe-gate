# managed by project-template: change it upstream

.PHONY: web-dev web-build e2e

# The one source of the web app's dev port; next dev and next start read PORT.
WEB_PORT ?= 3001
# e2e runs its own servers on other ports, so a running make dev never gets in the way.
E2E_WEB_PORT ?= 3101

DEV_TARGETS += web-dev

# The error reporter's logger needs APP_ENV; a value in the shell wins.
web-dev: ## Start the web app in watch mode on WEB_PORT
	PORT=$(WEB_PORT) APP_ENV="$${APP_ENV:-local}" pnpm --dir apps/web run dev

# The web app's build script builds packages/core first (Next bundles its dist), then moves the source maps.
web-build: ## Build the web app for production (next build), then move its source maps out of the served folder
	pnpm --dir apps/web run build

check: web-build

# Playwright starts the web servers on the production build and stops them after the run.
e2e: ## Build the web app, then run the Playwright tests against the production build (needs Chromium)
	pnpm --dir apps/web run build
	E2E_WEB_PORT=$(E2E_WEB_PORT) pnpm exec playwright test
