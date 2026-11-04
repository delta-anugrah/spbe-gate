import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { expect, it } from "vitest";
import { checkDocs } from "./check-doc-links.mjs";

const STANDARD = "docs/CODING-STANDARD.md";

function project(files: Record<string, string>) {
  const root = mkdtempSync(join(tmpdir(), "doc-links-"));
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, name)), { recursive: true });
    writeFileSync(join(root, name), text);
  }
  return root;
}

it("flags a cited path that does not exist", () => {
  const found = checkDocs(project({ "README.md": "See `src/missing.ts` now.\n" }));
  expect(found.missingPaths).toContainEqual({ file: "README.md", path: "src/missing.ts" });
});
it("accepts a cited path that exists", () => {
  const root = project({ "README.md": "See `docs/TODO.md`.\n", "docs/TODO.md": "# TODO\n" });
  expect(checkDocs(root).missingPaths).toEqual([]);
});
it("flags an unknown rule id", () => {
  const found = checkDocs(project({ "README.md": "Rule SEC-99 applies.\n" }));
  expect(found.unknownRuleIds).toContainEqual({ file: "README.md", id: "SEC-99" });
});
it("accepts a rule id listed in the coding standard", () => {
  const root = project({ "README.md": "Rule SEC-1 applies.\n", [STANDARD]: "| SEC-1 | x |\n" });
  expect(checkDocs(root).unknownRuleIds).toEqual([]);
});
it("ignores paths inside fenced code blocks", () => {
  const found = checkDocs(project({ "README.md": "```\nrun `src/missing.ts`\n```\n" }));
  expect(found.missingPaths).toEqual([]);
});
it("ignores urls", () => {
  const found = checkDocs(project({ "README.md": "See `https://example.com/a/b`.\n" }));
  expect(found.missingPaths).toEqual([]);
});
it("ignores spans with spaces, globs and placeholders", () => {
  const text = "`make a/b` `src/*.ts` `<dir>/x` `$HOME/x` `~/x` `-f/x` `{a}/b` `@scope/pkg`\n";
  expect(checkDocs(project({ "README.md": text })).missingPaths).toEqual([]);
});
