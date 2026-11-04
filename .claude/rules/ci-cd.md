---
paths:
  - ".github/**"
  - "deploy/**"
  - "Makefile"
  - "Dockerfile*"
---

<!-- managed by project-template: change it upstream -->

# CI and deploy rules

Full rules: `docs/CODING-STANDARD.md`. Cite the ID in reviews.

- MAINT-4: zero warnings, every disabled rule has a reason.
- SEC-4: no secrets in code, workflows or images.
- MAINT-8: one-line comments only where the why is not obvious.
- MAINT-9: one responsibility per script and job.
- GIT-1: no AI attribution in commits, PRs or tags.
- PROD-4: health, readiness and version endpoints stay wired.
