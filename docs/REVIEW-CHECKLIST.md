<!-- managed by project-template: change it upstream -->

# Review checklist

Ordered by rule ID. Each line is a question; the answer for a good change is yes. The rule text is in [the coding standard](CODING-STANDARD.md).

## Security

- [ ] SEC-1: Is every external input validated by a schema that rejects unknown keys?
- [ ] SEC-2: Does authorization run on the server, deny by default, with no user, tenant, role or price taken from the request body?
- [ ] SEC-3: Is all SQL parameterized, with identifiers only from constants?
- [ ] SEC-4: Are there no secrets in code, git or logs?
- [ ] SEC-5: Do responses carry the security headers, CSP, strict CORS and safe cookies?
- [ ] SEC-6: Do webhooks check an HMAC over the raw body, a timestamp, and dedupe by event ID?
- [ ] SEC-7: Are user-supplied URLs fetched only through the SSRF-safe client?
- [ ] SEC-8: Do public routes have rate limits and body size limits?
- [ ] SEC-9: Is every seed and fixture synthetic, with no production data outside production?

## Production behavior

- [ ] PROD-1: Can an error reach a user in any form other than the standard error response?
- [ ] PROD-2: Does each log line carry the fixed fields and the request ID, with PII redacted?
- [ ] PROD-3: Does every outbound call have a timeout, and do only idempotent calls retry?
- [ ] PROD-4: Are the liveness, readiness and version endpoints and graceful shutdown intact?
- [ ] PROD-5: Is every new config variable in the schema and in `.env.example`?

## Data

- [ ] DATA-1: Do multi-step writes run in one transaction, with no external call inside it?
- [ ] DATA-2: Is every check-then-write atomic?
- [ ] DATA-3: Do POST routes with side effects require an `Idempotency-Key`?
- [ ] DATA-4: Is money stored as integer minor units?
- [ ] DATA-5: Is time stored in UTC and the clock injected?
- [ ] DATA-6: Are public IDs UUIDv7, with no sequential ID exposed?
- [ ] DATA-7: Is every migration forward-only, and is no applied migration edited?
- [ ] DATA-8: Are sensitive actions written to the audit log?

## Scale

- [ ] SCALE-1: Is the process stateless between requests?
- [ ] SCALE-2: Does heavy or slow work go to the worker?
- [ ] SCALE-3: Do list endpoints use cursor pagination with a maximum page size?
- [ ] SCALE-4: Are jobs idempotent, retried with backoff, and dead-lettered when exhausted?

## Efficiency

- [ ] EFF-1: Are there no N+1 queries, and do frequent queries have an index?
- [ ] EFF-2: Does every cache have a TTL or an invalidation rule?

## Maintainability

- [ ] MAINT-1: Are there no hardcoded strings or magic numbers?
- [ ] MAINT-2: Do modules follow the layering and talk only through services?
- [ ] MAINT-3: Does the code pass strict TypeScript with no `any` or `@ts-ignore`?
- [ ] MAINT-4: Are there zero lint warnings, and does every disabled rule state a reason?
- [ ] MAINT-5: Is the code formatted and within the size limits?
- [ ] MAINT-6: Does a decision with lasting impact have an ADR that names its enforcer?
- [ ] MAINT-7: Are the docs in `docs/DOCS-MAP.md` updated, and are TODO and PROGRESS current?
- [ ] MAINT-8: Are comments one line, only where the why is not obvious, with no commented-out code?
- [ ] MAINT-9: Does each module and function have one responsibility, wired in the composition root?
- [ ] MAINT-10: Is each piece of logic, constant and type defined once?

## Git

- [ ] GIT-1: Are commits Conventional Commits in English, with no AI attribution?
- [ ] GIT-2: Does the branch name follow `<type>/<kebab>`, and is the PR under 400 changed lines?
