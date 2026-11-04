<!-- managed by project-template: change it upstream -->

<!-- The PR title must be a Conventional Commit: type(scope): summary, imperative, at most 72 characters. -->

## Summary

What changed and why, in 1 to 3 lines.

## Changes

- One line per change in behavior, API, config, schema or dependencies.
- Docs: <files updated, or not needed: reason>

## Verification

<!-- prettier-ignore -->
| Command | Result |
| --- | --- |
| `make check` | |

## Risk & rollback

- Risk: low | medium | high, and why.
- Rollback: how to undo it.
- Migrations and new env vars: none, or list them.

## Checklist

- [ ] `make check` is green
- [ ] Tests added, with a failing test first for bug fixes
- [ ] Docs, ADR and `.env.example` updated
- [ ] No secrets
- [ ] No AI attribution

Closes #
