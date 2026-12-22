<!-- managed by project-template: change it upstream -->

# Contributing

## Set up

1. Run `make doctor` and fix what it reports.
2. Run `make setup` to install dependencies.
3. Run `make check` before every PR. It runs formatting, lint, types, tests, duplication, docs, comment, workflow policy, `.env.example` and Claude layer checks, and with an api the OpenAPI, Postman and API types drift check (`make check-api-docs`). CI runs `make ci`: `make check`, `make lint-workflows` and, with a database, `make db-check` and `make coverage`. Those need Docker, because the integration tests run against the compose Postgres. With the web app, a separate e2e workflow runs `make e2e` nightly on `dev` and on PRs that touch `apps/web`, `e2e`, `playwright.config.ts`, `packages/core` or the lockfile (the promote workflow can call it once it exists); it needs Chromium, plus Docker with an api, and is not part of `make ci`.
4. Coverage: 80% lines and 75% branches for `packages/core/src` and every `apps/*/src/modules/**/*.service.ts`. With a database, `make coverage` measures it over unit and integration tests together, because DB-backed code is only reached by integration tests; without one, `make test` measures it.

Run `make configure` to change the project answers (domains, deploy target and the rest) when they change. It can also add or remove components (web, api, worker); it then refreshes the pnpm lockfile, so review that diff and commit both. Scripts can pass extra copier flags with `COPIER_ARGS`. Run `make help` to see every target.

## Branches and commits

- Open PRs into `dev`. Name branches `<type>/<kebab>`.
- Write commits as Conventional Commits in English: `type(scope): summary`.
- Never add AI attribution to commits or PR bodies. A hook and CI both reject it.

## Pull requests

- Fill in every section of the PR template in `.github/pull_request_template.md`: replace each placeholder and fill the Verification Result column. The PR title is at most 72 characters.
- Keep docs in step with code. `docs/DOCS-MAP.md` lists which docs each code area affects.
- Follow the rules in `docs/CODING-STANDARD.md` and the review steps in `docs/REVIEW-CHECKLIST.md`.
- A decision with lasting impact gets an ADR. See `docs/adr/README.md`.

## Claude layer

The `CLAUDE.md`, agents, skills, rules and hooks under `.claude` are checked by `make ai-lint`, which `make check` runs. It validates frontmatter, backticked paths, hook commands, the `AGENTS.md` symlink, the hook tests and commit attribution. Set `AI_LINT_BASE` to change the base branch it compares commits against (default: the dev branch on origin).

## Workflows and hooks

The workflows under `.github` and the hooks in `.husky` are owned by project-template, except `.github/workflows/python.yml`, which belongs to this project and has an `e2e` job that runs every Playwright spec with the edge installed, and `.github/workflows/rilis.yml`, also this project's: a vX.Y.Z tag on `dev` builds the PC SPBE bundle and its unsigned manifest into a draft release (secret `AGEN_LOKASI_TOKEN`; signing and publishing: `deploy/pc-spbe/README.md`, Release). Change the template-owned ones upstream, not here.

`.husky/pre-push` is this project's too. Before a push it runs Prettier on the files changed since origin/dev (`PRE_PUSH_BASE=main` for a hotfix), then the doc link check. When the branch has a PR, it also runs `check-pr` and `check-docs-impact` on the PR's title and body; without a PR the docs check only warns. These are the pr-lint and verify failures that cost a CI round. Skip it with `git push --no-verify`.
