---
name: template-update
description: Pulls a new project-template version into this repo with copier update, resolves conflicts and opens a PR. Use only when the owner asks to update from the template.
disable-model-invocation: true
---

<!-- managed by project-template: change it upstream -->

# Template update

1. Start from a clean branch off `dev`: `git status --short` must be empty. Create a branch named chore/template-update.
2. Run `copier update --trust --defaults --conflict rej`. Note the old and new template versions from its output.
3. Find conflicts with the commands below (the first finds reject files, the second inline markers). Resolve every one by hand: keep the template change in files listed in `.template-owned`, keep the project change everywhere else (a `!` line there excludes a path from that list, such as the generated Kysely types), then delete the reject file. Both commands must print nothing at the end.

```bash
find . -name '*.rej' -not -path './node_modules/*'
git grep -n '^<<<<<<< '
```

4. Run `pnpm install --no-frozen-lockfile` (the template may have changed dependencies, and `make setup` refuses a stale pnpm lockfile), then `make check`. Fix what breaks, and review the lockfile diff before you commit it.
5. Read the template changelog entries between the two versions. Check that new answers and new files fit this project.
6. Commit as `chore: update template to <version>`. Open the PR with the same title, using the `pre-pr` skill for the body. Ask the owner before pushing.
