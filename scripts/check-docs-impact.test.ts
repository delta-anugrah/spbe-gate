import { expect, it } from "vitest";
import { checkDocsImpact, globToRegExp, parseDocsMap } from "./check-docs-impact.mjs";

const MAP = [{ area: "Makefile", docs: ["README.md", "CONTRIBUTING.md"] }];
const PLAIN = "## Summary\n";

const check = (changedFiles: string[], prBody = PLAIN, author = "alice") =>
  checkDocsImpact({ changedFiles, map: MAP, prBody, author });

it("flags a mapped area changed without its docs", () => {
  expect(check(["Makefile"]).join("\n")).toContain("docs not updated for Makefile");
});
it("accepts the change when a doc changes too", () => {
  expect(check(["Makefile", "README.md"])).toEqual([]);
});
it("accepts a stated reason", () => {
  const body = `${PLAIN}- Docs: not needed: rename an internal target\n`;
  expect(check(["Makefile"], body)).toEqual([]);
});
it("rejects a stated waiver with no reason", () => {
  const body = `${PLAIN}- Docs: not needed:\n`;
  expect(check(["Makefile"], body).join("\n")).toContain("docs not updated for Makefile");
});
it("ignores unmapped files", () => {
  expect(check(["src/x.ts"])).toEqual([]);
});
it("skips bot authors", () => {
  expect(check(["Makefile"], PLAIN, "renovate[bot]")).toEqual([]);
});
it("matches a doc folder entry ending in a slash", () => {
  const map = [{ area: "api/**", docs: ["docs/api/"] }];
  const args = { map, prBody: PLAIN, author: "a" };
  expect(checkDocsImpact({ ...args, changedFiles: ["api/a.ts", "docs/api/x.md"] })).toEqual([]);
});
it("converts globs", () => {
  expect(globToRegExp(".github/workflows/**").test(".github/workflows/ci.yml")).toBe(true);
  expect(globToRegExp("*.ts").test("a/b.ts")).toBe(false);
  expect(globToRegExp("a?.ts").test("ab.ts")).toBe(true);
});
it("parses the docs map table", () => {
  const table =
    "| Code area (glob) | Docs to update |\n| --- | --- |\n| `Makefile` | `README.md`, `docs/` |\n";
  expect(parseDocsMap(table)).toEqual([{ area: "Makefile", docs: ["README.md", "docs/"] }]);
});
