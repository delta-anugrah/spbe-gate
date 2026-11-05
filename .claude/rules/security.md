---
paths:
  - "**/auth/**"
  - ".env.example"
  - ".claude/**"
---

<!-- managed by project-template: change it upstream -->

# Security rules

Full rules: `docs/CODING-STANDARD.md`. Cite the ID in reviews.

- SEC-1: validate every external input.
- SEC-2: authz on the server, deny by default.
- SEC-4: no secrets in git, production refuses default credentials.
- SEC-6: webhooks need HMAC, timestamp and dedupe.
- SEC-9: staging and local never hold production data.
- PROD-5: every variable is listed in .env.example.
- DATA-8: audit log for auth events and admin actions.
