# managed by project-template: change it upstream

.PHONY: help doctor configure setup dev fmt fmt-check lint typecheck test test-hooks dup-check check-docs check-comments check-workflows check-env-example ai-lint lint-workflows check ci

.DEFAULT_GOAL := help

help: ## Show this list
	@grep -h -E '^[a-z][a-z0-9-]*:.*## ' $(MAKEFILE_LIST) | sed -e 's/:.*## /\t/' | sort

doctor: ## Check local tools and versions
	bash scripts/doctor.sh

# Extra copier update flags, for example --defaults --data-file answers.yml when a script runs it.
COPIER_ARGS ?=

# The answers can add components and their dependencies, so the lockfile is refreshed, not frozen.
configure: ## Change the project answers (components, domains, deploy target, ...), then refresh the dependencies
	copier update --trust --vcs-ref=:current: $(COPIER_ARGS)
	pnpm install --no-frozen-lockfile

setup: ## Install dependencies
	if [ -f pnpm-lock.yaml ]; then pnpm install --frozen-lockfile; else pnpm install; fi

dev: ## Start every app (api, web) in watch mode at once
	@test -n "$(DEV_TARGETS)" || { echo "make dev: this project has no api or web app to start" >&2; exit 1; }
	@$(MAKE) --no-print-directory -j $(words $(DEV_TARGETS)) $(DEV_TARGETS)

fmt: ## Format all files
	pnpm run format

fmt-check: ## Check formatting
	pnpm run format:check

lint: ## Run ESLint
	pnpm run lint

typecheck: ## Run the TypeScript build check
	pnpm run typecheck

test: ## Run unit tests
	pnpm run test

test-hooks: ## Run the Claude hook tests
	python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

dup-check: ## Find duplicated code
	pnpm exec jscpd .

check-docs: ## Check doc links and rule IDs
	node scripts/check-doc-links.mjs

check-comments: ## Check comments (one line, no dead code)
	node scripts/check-comments.mjs

check-workflows: ## Check workflow policy (pins, permissions, timeouts)
	node scripts/check-workflows.mjs

check-env-example: ## Check .env.example lists exactly the config keys
	node scripts/check-env-example.mjs

ai-lint: ## Check the Claude layer (frontmatter, links, hooks, guard table)
	node scripts/ai-lint.mjs

ACTIONLINT = rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667
ZIZMOR = ghcr.io/zizmorcore/zizmor:1.31.1@sha256:42d409dbb851d4c5d35a058cf042b828bea1e3f2884378c526eb0974780e18d9

lint-workflows: ## Lint workflows with actionlint and zizmor (needs Docker)
	docker run --rm -v "$(CURDIR)":/repo -w /repo $(ACTIONLINT)
	docker run --rm -v "$(CURDIR)":/repo -w /repo $(ZIZMOR) --offline .github/workflows

check: fmt-check lint typecheck test dup-check check-docs check-comments check-workflows check-env-example ai-lint ## Run every check

ci: check lint-workflows ## Run what CI runs

-include make/*.mk
-include project.mk
