<!-- managed by project-template: change it upstream -->

# The Claude layer

This folder sets up Claude Code for this repo. It is a guard rail, not a security boundary: it stops honest mistakes, and a determined person or a clever command can still get around it. Real protection is branch rules, CI and secrets kept out of the repo.

## Files

- `.claude/settings.json`: shared permissions and hooks. Bypass mode is off (`disableBypassPermissionsMode` under `permissions`), and Claude adds no attribution to commits or PRs. Personal overrides go in a local settings file that git ignores.
- `.claude/hooks/*.py`: small Python scripts Claude Code runs on events. They need Python 3.9 or newer, share `.claude/hooks/hooklib.py`, and `make doctor` checks that `python3` is there and `make test-hooks` runs their tests.
- `.claude/agents/*.md`: read-only reviewers. They report findings and never edit files.
- `.claude/skills/<name>/SKILL.md`: step-by-step procedures Claude follows when you ask for them.

## What each hook does

- `bash_guard`: blocks or asks before risky shell commands (force-push, `reset --hard`, deploys). It denies reading or searching secret files, in any letter case and also through a wildcard, brace or backslash aimed at them (`cat .e*`), and asks when a reader's file argument holds any other wildcard, brace, variable or backslash (`cat src/*.ts`, `cat $F`). To search for a secret file's name, escape the dot (`grep -rn '\.env' docs`).
- `file_guard`: asks before an edit to a file listed in `.template-owned` (or to that list), stops edits to environment files, lockfiles, generated files and applied migrations, and stops reads, searches (`Grep`) and file listings (`Glob`) of environment files (except `.env.example`), `*.pem` and `*.key` files and `~/.ssh` and `~/.aws`, inside the project or outside it.
- `readonly_bash`: limits the read-only agents to an allowlist of read-only shell commands, and refuses file arguments with a wildcard, variable or backslash (name the files).
- `post_edit`: formats and lints a file right after Claude edits it.
- `stop_gate`: runs typecheck and the affected tests before Claude says it is done. A retry with `stop_hook_active` set is not checked again, so it cannot loop.
- `session_brief`: shows the branch, dirty files, top TODO items and the last PROGRESS entry at session start.
- `docs_guard`: asks Claude to update docs when code changed.
- `session_guard`: suggests a new session when the context gets too full: a notice at 60% and a handoff request at 75% of `CLAUDE_CONTEXT_WINDOW` (default 200000).

## What each agent does

- `rule-reviewer`: reviews a diff against the coding standard.
- `security-reviewer`: reviews a diff or audits the repo for security problems.
- `qa-runner`: runs the checks and reports RAN, NOT RUN and a verdict.
- `release-gate`: answers GO or NO-GO before a release and never tags. It needs the `docs-sync` result from its caller; without it the answer is NO-GO.
- `docs-sync`: checks every doc against the code.
- `db-reviewer`: reviews migrations and queries.
- `qa-explorer`: tests the running app through the browser, never on prod.
- `deps-reviewer`: reviews Renovate PRs.

## What each skill does

- `kickoff`: guides the first session.
- `verify`: runs the checks (quick or full).
- `pre-pr`: gets a branch ready for a PR.
- `handoff`: writes the PROGRESS entry and the next-session prompt.
- `write-adr`: writes an architecture decision record.
- `new-module`: scaffolds a new module.
- `template-update`: pulls a new template version into the repo.
- `write-skill`: turns a repeated procedure into a skill.
- `new-migration`: adds a database migration the safe way (only with Postgres).
- `new-worktree`: opens a second folder for a parallel track, with its own ports (web, edge, and `E2E_AGEN_PORT` for `make e2e`).
- `remove-example`: removes the orders example module (only with the api; run it on request).
- `setup-pc-spbe`: installs and checks a PC SPBE and its tablet; its troubleshooting covers an RFID reader that reads nothing (GRIT `uhf_tcp` Active mode, Electron `electron_tcp` port 6000 and its network route), the gate speaker ("Tes suara" on Setelan Gate, `speaker` in the edge config, ALSA) a tablet that sees the hotspot but gets no address after the Wi-Fi card was used as a client, and the tablet's DNS on the PC (10.42.0.1) plus what an offline PC looks like (Cloud light "terputus", SPA/LO saved unchecked), and the ESP32 relay pulse per barrier (Palang 1 up/down = pulse 1/2, Palang 2 = pulse 3/4; editable on Perangkat > Palang > Nomor relay, Vicki's new wiring is up 2/4, down 3/3), and the ESP32 access bridge for a tablet or laptop (port 8037, Perangkat > Palang) plus its traffic log and inbox (port 8038), and an ESP32 loop that never changes (seen live on Perangkat > Loop; `loops`, the same `loop_input` for IN and OUT of one gate, the loop door on port 8039, the 60 s rest of a tag that just passed) and a barrier that only lowers on Selesai (no `loops` yet: the config.yaml lines for an installed PC), and "Sensor loop tidak terbaca" (the ESP32 does not answer: Selesai, then the remote), and the gate CCTV relay (`spbe-cctv`: no VPN yet, a changed tailnet address, the relay secret in the cloud vault), and poor plate reads with a fine live view (the camera's ISAPI picture on port 80, the `picture from <host> failed` line and its 10 s rest, `identify_s` 10 set by hand on an installed PC) or a smeared camera and blurry preview (RTSP over TCP and 1280 px previews by default, a hand-made override), and an RFID reader that shows connected but reads nothing (the edge reopens a link silent for 60 s; power-cycle the reader if taps still read nothing).

## Add a local guard rule

Add project-specific rules to `RULES` in `.claude/hooks/guard_local.py`. The template never overwrites that file. Each rule is a tuple `("deny" or "ask", regex, reason)`. The regex matches at the start of a command, after any separator (`;`, `&&`, `|`) or wrapper (`sudo`, `bash -c`, `ssh host`), so `r"make\s+nuke\b"` catches `cd x && make nuke` but not `grep make nuke docs`. A deny wins over an ask. Run `make test-hooks` after a change.

## Turn off bypass mode protection

Delete `disableBypassPermissionsMode` from the `permissions` block of `.claude/settings.json`. Do this only if the team really needs `--dangerously-skip-permissions`.
