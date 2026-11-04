---
name: verify
description: Runs the project checks and reports what ran and what did not. Use before saying a change is finished, before a commit or PR, or when asked whether lint, types and tests still pass. Argument quick runs make check; full runs make ci and the qa-runner agent.
argument-hint: "[quick|full]"
---

<!-- managed by project-template: change it upstream -->

# Verify

Run from the repo root and read the output before claiming anything.

| Mode              | Steps                                                                           |
| ----------------- | ------------------------------------------------------------------------------- |
| `quick` (default) | `make check`                                                                    |
| `full`            | `make ci`, then dispatch the `qa-runner` agent and pass it the `make ci` result |

- `make ci` needs Docker. If Docker is not running, run `make check` instead and list `make lint-workflows` as NOT RUN with that reason.
- If a check fails, fix the cause and rerun from the failed step. Never disable a test, add a lint ignore or loosen a type to get green.
- A test that already failed before your change: prove it on a clean checkout (for example a scratch `git worktree`), then tell the user. Never use plain `git stash`: it is shared by every worktree and session.

## Report

Two lists. One line per check, with exact numbers from the output.

```markdown
RAN

- `make check`: pass, 42 tests

NOT RUN

- `make lint-workflows`: Docker is not running
```

A check that was not run is never reported as passing.
