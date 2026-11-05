---
paths:
  - "apps/web/**"
---

<!-- managed by project-template: change it upstream -->

# Web rules

Full rules: `docs/CODING-STANDARD.md`. Cite the ID in reviews.

- SEC-5: security headers, CSP, safe cookies.
- PROD-1: generic error pages, never raw errors.
- MAINT-1: UI text in i18n files, no hardcoded strings.
- MAINT-3: strict TypeScript, no any.
- MAINT-9: one responsibility per component and function.
- MAINT-10: shared code goes to one place, not copied.
