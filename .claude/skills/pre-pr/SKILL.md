---
name: pre-pr
description: Gets a branch ready for a pull request. It reads the full diff, runs the checks, gets rule, security and (for database changes) db reviews, then drafts the PR title and body and validates them. Use before opening or updating a PR. Never commits, pushes or opens the PR.
---

<!-- managed by project-template: change it upstream -->

# Pre-PR

This skill prepares the PR text. It never commits, pushes or opens the PR.

1. Fetch the base: `git fetch origin dev`. Then read the whole diff: `git diff origin/dev...HEAD`, plus `git status --short -uall` for untracked files, which a diff does not show.
2. Run the `verify` skill in `quick` mode. Stop and fix if it fails.
3. Dispatch these agents, each with the diff and the changed file list, and wait for all of them:
   - `rule-reviewer`
   - `security-reviewer`
   - `db-reviewer`, only when `db/**` or a repository file changed
4. Fix every blocking finding, then rerun `verify` in `quick` mode. Report non-blocking findings to the user.
5. Draft the title and body from `.github/pull_request_template.md`. The title is a Conventional Commit in English, at most 72 characters. Fill every section. The Verification table lists only commands that ran. Add a `- Docs:` line (files updated, or `not needed: <reason>`). Never add AI attribution.
6. Check the draft with the repo script, writing the title and body to variables first:

```bash
PR_TITLE="<title>" PR_BODY="<body>" PR_AUTHOR="<github user>" node scripts/check-pr.mjs
```

7. Fix the draft until the script passes. Show the user the title, the body and the reviewer findings, and stop.
