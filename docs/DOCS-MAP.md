# Docs map

Maps each code area to the docs it affects (MAINT-7). A PR that touches an area must also touch one of its docs, or say `- Docs: not needed: <reason>` in the PR body. A doc entry ending in `/` means any file under that folder. Add a row for every new area.

| Code area (glob)       | Docs to update                         |
| ---------------------- | -------------------------------------- |
| `Makefile`             | `README.md`, `CONTRIBUTING.md`         |
| `.env.example`         | `README.md`                            |
| `.github/workflows/**` | `CONTRIBUTING.md`                      |
| `.husky/**`            | `CONTRIBUTING.md`                      |
| `.claude/**`           | `.claude/README.md`, `CLAUDE.md`       |
| `scripts/**`           | `CONTRIBUTING.md`                      |
| `packages/core/**`     | `docs/CODING-STANDARD.md`, `README.md` |

Web areas:

| Code area (glob)       | Docs to update                         |
| ---------------------- | -------------------------------------- |
| `apps/web/**`          | `README.md`, `docs/CODING-STANDARD.md` |
| `make/web.mk`          | `README.md`                            |
| `e2e/**`               | `README.md`, `CLAUDE.md`               |
| `playwright.config.ts` | `README.md`, `CLAUDE.md`               |

Project areas:

| Code area (glob)         | Docs to update                                                           |
| ------------------------ | ------------------------------------------------------------------------ |
| `edge/spbe_edge/**`      | `docs/SPEC-EDGE.md`, `docs/STATUS.md`, `docs/FLOW-GATE.md` (alur palang) |
| `edge/migrations/**`     | `docs/SPEC-DATA.md`                                                      |
| `central/**`             | `docs/SPEC-CENTRAL.md`                                                   |
| `tools/**`               | `README.md`                                                              |
| `project.mk`             | `README.md`, `CLAUDE.md`                                                 |
| `apps/web/src/app/**`    | `docs/STATUS.md`                                                         |
| `apps/web/src/server/**` | `docs/SPEC-EDGE.md`, `docs/SPEC-DATA.md`                                 |
