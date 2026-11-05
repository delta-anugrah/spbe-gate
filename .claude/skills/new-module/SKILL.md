---
name: new-module
description: Scaffolds a new package under packages/<name>/ with source, test, tsconfig and vitest registration, then runs the checks. Use when adding a module or library package to the monorepo. Argument is the module name in kebab-case.
argument-hint: "<name>"
---

<!-- managed by project-template: change it upstream -->

# New module

`<name>` is kebab-case. `<Name>` is the same in PascalCase (`user-profile` becomes `UserProfile`).

1. Stop if `packages/<name>/` already exists. Read `packages/core/` once: the new package mirrors its layout.
2. Copy each template to its place, replacing `{{name}}`, `{{Name}}` and `{{scope}}` (the scope is the name in `packages/core/package.json` without the leading `@` and without the trailing slash and package name):
   - `.claude/skills/new-module/templates/package.json.tpl` to `packages/<name>/package.json`
   - `.claude/skills/new-module/templates/tsconfig.json.tpl` to `packages/<name>/tsconfig.json`
   - `.claude/skills/new-module/templates/index.ts.tpl` to `packages/<name>/src/index.ts`
   - `.claude/skills/new-module/templates/module.ts.tpl` to `packages/<name>/src/<name>.ts`
   - `.claude/skills/new-module/templates/module.test.ts.tpl` to `packages/<name>/src/<name>.test.ts`
3. Add `{ "path": "./packages/<name>" }` to `references` in the root `tsconfig.json`, so `make typecheck` builds the package.
4. Register the tests: add `unitProject("<name>", "packages/<name>")` to the `projects` list in `vitest.config.ts`.
5. Add a row to `docs/DOCS-MAP.md`: code area `packages/<name>/**`, docs to update the doc that describes the module (create it if none exists).
6. Run `pnpm install` once (not `make setup`: it freezes the lockfile, and the new workspace package changes it). Commit the updated lockfile. Then run `make check` and fix what breaks.
7. Replace the placeholder code with the real module. Keep the test: every module ships with a test.
