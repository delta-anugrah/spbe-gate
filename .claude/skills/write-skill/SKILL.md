---
name: write-skill
description: Captures a repeated or complex procedure as a new project skill. Use when a task has many steps, came up a second time, or the owner says to make a skill.
---

<!-- managed by project-template: change it upstream -->

# Write a skill

1. Pick a short kebab-case `<name>` that says what the skill does.
2. Create `.claude/skills/<name>/SKILL.md` with this frontmatter first:

```yaml
---
name: <name>
description: <what it does and when to use it, 20 to 1024 characters>
---
```

3. Rules for the file:
   - `name` equals the folder name.
   - The description says when to use it, not only what it is.
   - Add `disable-model-invocation: true` when the skill has side effects (push, tag, deploy, delete data).
   - No secrets, passwords, hosts or IPs.
   - Paths cited in backticks must exist, or be written as placeholders (`packages/<name>/`) or globs.
   - Steps are numbered and short. One action per step.
4. Add one line for it to `CLAUDE.md` section 7, and to the skills list in `.claude/README.md` if the repo has one.
5. Run `make ai-lint` and `make check`. Fix what they report.
6. Name the new skill in the final report. A skill useful in every project goes in `docs/TODO.md` as "move to template".

Skills that the template owns are listed in `.template-owned`. A skill you write yourself is not listed there, so `copier update` leaves it alone.
