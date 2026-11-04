---
name: write-adr
description: Writes an architecture decision record (ADR) for a decision with lasting impact. Use when a choice will be hard to undo, shapes the structure, or someone will later ask why it was made.
---

<!-- managed by project-template: change it upstream -->

# Write an ADR

1. Find the next number: list `docs/adr/` and take the highest `NNNN` plus one, padded to four digits.
2. Copy `docs/adr/0000-template.md` to `docs/adr/<NNNN>-<kebab-title>.md`. Remove the managed header line from the copy: the ADR belongs to the project.
3. Fill every heading: Status, Date (today, `YYYY-MM-DD`), Deciders, Context, Decision, Alternatives, Consequences and **Enforced by**.
4. **Enforced by** names a real thing: a test, a lint rule, a script or a review step. If nothing enforces the decision yet, write the missing piece as an item in `docs/TODO.md` and say so in the ADR.
5. Add one row to the table in `docs/adr/README.md`: number, title and status.
6. Run `make check` and show the user the new file.
7. An ADR that replaces an older one: set the old one's status to `superseded by ADR NNNN`.
