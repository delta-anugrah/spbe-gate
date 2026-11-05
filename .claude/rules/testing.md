---
paths:
  - "**/*.test.ts"
  - "**/*.spec.ts"
  - "e2e/**"
---

<!-- managed by project-template: change it upstream -->

# Testing rules

Full rules: `docs/CODING-STANDARD.md`. Cite the ID in reviews.

- MAINT-10: tests may repeat code for clarity.
- DATA-5: inject the clock, no new Date() in tests.
- SEC-9: fixtures and seeds are synthetic, never production data.
- SEC-2: cover the cross-tenant case for every route.
- MAINT-1: test names and import paths are exempt from the magic-string rule.
