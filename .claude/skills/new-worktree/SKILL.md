---
name: new-worktree
description: Sets up a git worktree so another Claude session works on this repo in its own folder and branch, then installs it and runs the baseline checks. Use when starting a second Claude session in parallel, or when two sessions share one folder (a commit takes the other's half-done files, a branch switch moves both).
argument-hint: "<track> <branch> [base]"
---

# New worktree

`<track>` names the folder (`edge`, `web`), `<branch>` follows GIT-2, `<base>` is the branch to start from: `dev`, or the unmerged branch the work builds on.

1. Run `git worktree list` from the main folder. Stop if the track already has a worktree.
2. Create it next to the main folder:

   ```bash
   git worktree add ../spbe-gate-<track> -b <branch> <base>
   ```

3. Copy the ONNX models into the new `edge/models/`, or run `make models` there.
4. Copy the local test videos folder (video, gitignored) when the session runs the ANPR camera.
5. In the new folder run `make setup` (it also runs `make edge-install` and `make models`). Never copy a venv: its editable install still points at the old folder.
6. Run the baseline there: `make test-edge`, then `make test`. Report failures before any work starts.
7. Give the new session its own ports whenever both sessions run the app. The local Postgres needs nothing: each folder keeps its own in its .devdata folder and picks a free port.

   ```bash
   make up EDGE_PROCESS_PORT=8002 WEB_PORT=8020
   E2E_AGEN_PORT=3198 make e2e E2E_WEB_PORT=3102
   ```

8. Tell the owner to open the folder in a new VS Code window and start Claude there, one track per session.
9. If `<base>` was not `dev`: once the base lands in `dev`, and before the first push, run `git rebase --onto dev <base>` (after a push it would need a force-push).

## While two sessions run

- Each session keeps to its own track, so the changes stay in different folders (`apps/web/`, `edge/`).
- One new Alembic migration at a time across sessions: two make two heads.
- Keep edits to the shared docs (`docs/TODO.md`, `docs/PROGRESS.md`, `docs/STATUS.md`) small; they conflict first.
- Run the heavy checks in one session at a time (the eslint trap in `CLAUDE.md` section 6).
- The laptop has one webcam: open the face pages (Absen, Daftar) in one session only.

## On the Windows dev laptop

`make`, `uv`, `pnpm` and `gitleaks` are not on PATH there yet (T-4). Until they are, run the commands of the targets in `Makefile` and `project.mk` directly:

- pnpm: `corepack enable --install-directory <dir> pnpm`, then put the Node from fnm (the version in `.nvmrc`) and `<dir>` first on PATH.
- uv: `python -m venv <dir>`, then `<dir>/Scripts/pip install uv`.
- gitleaks (the pre-commit hook runs it): WinGet installed it in its Gitleaks package folder under the user's WinGet Packages folder; put that folder on PATH before `git commit`.
