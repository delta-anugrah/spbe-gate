---
name: kickoff
description: Runs the first session of a new project. It checks the setup, interviews the owner, then fills CLAUDE.md, the README description and the first PROGRESS entry. Use once, right after the repo is created from the template, when the user says "kickoff".
disable-model-invocation: true
---

<!-- managed by project-template: change it upstream -->

# Kickoff

Run this once, in the first session. It changes no code and never commits or pushes.

1. Run `make doctor`. Fix what it reports (a missing tool is the owner's job to install; say which).
2. Run `make setup`, then `make check`. Both must pass before anything else. If `make check` fails on a fresh render, stop and say so.
3. Ask the owner, in plain words, as one numbered list of at most 10 questions:
   - What is the project for, and who uses it?
   - What must the first version do, and what is out of scope?
   - Which parts exist (API, web, worker, database)? Which are not needed yet?
   - Which data or accounts are sensitive?
   - Where will it run (deploy target), and is there a deadline?
   - Which words or names must stay fixed (product name, domain terms)?
4. Do not guess. Anything the owner does not know goes into `docs/TODO.md` as an open question.
5. Fill `CLAUDE.md` section 1 (what this is, 2 to 4 lines) and the description in `README.md`.
6. Write the first entry at the top of `docs/PROGRESS.md`, in the format described there: what was set up, test results from the commands that ran, what is needed from the owner, next steps.
7. Add the first work items to `docs/TODO.md`, each with enough detail to start.
8. Show the diff of the files you changed and wait for the owner to review. Do not start building yet.
