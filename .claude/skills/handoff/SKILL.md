---
name: handoff
description: Closes a work session by updating docs/PROGRESS.md and docs/TODO.md so the next session can continue cold. Use when wrapping up, pausing, when the session-guard hook says to hand off, or when asked to "update progress" or "handoff".
---

<!-- managed by project-template: change it upstream -->

# Session handoff

This skill only writes docs. It never commits, pushes or changes code.

1. See what changed: `git status --short`, `git diff --stat`, `git log --oneline -15`.
2. Add a new entry at the top of `docs/PROGRESS.md`, right after the format block. Use the entry format described at the top of that file: heading `## YYYY-MM-DD · area · title (PR #n / tag)`, then parts 1 Result, 2 Tests, 3 Needed from you, 4 Next, plus Decisions only when one was made. Tests come only from commands that ran; anything not run is "not run" with the reason.
3. Move finished items out of `docs/TODO.md`. Open work stays; add new items with enough detail to start.
4. Move `docs/PROGRESS.md` entries older than one month to `docs/progress/<YYYY-MM>.md`, one file per month, newest first, same entry format.
5. Learned a lasting rule? Put it where it belongs (`CLAUDE.md` or a project rule file), not in PROGRESS.
6. Show the `docs/PROGRESS.md` and `docs/TODO.md` diff to the user.
7. End the reply with exactly this block, filled in:

```markdown
**New session:** this session is long; continue in a new one. Paste this:

> Continue <plan/task/step> in <repo>. Branch: <branch>. Done: <short summary>. Next: <exact next step>.
> Read first: <files>. Open questions: <list, or none>.
```
