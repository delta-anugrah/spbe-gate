import { expect, it } from "vitest";
import { checkComments, isChecked } from "./check-comments.mjs";

const TOO_LONG = "comment longer than one line";
const CODE = "commented-out code";

const messages = (text: string, file = "a.ts") => checkComments(text, file).join("\n");

it("flags two consecutive line comments", () => {
  expect(messages("// one\n// two\nconst a = 1;\n")).toContain(TOO_LONG);
});
it("allows a single line comment", () => {
  expect(checkComments("// why\nconst a = 1;\n", "a.ts")).toEqual([]);
});
it("flags a block comment that spans lines", () => {
  expect(messages("/**\n * Returns it.\n */\nexport const a = 1;\n")).toContain(TOO_LONG);
});
it("allows a one-line block comment", () => {
  expect(checkComments("/** Returns the UTC clock. */\nexport const a = 1;\n", "a.ts")).toEqual([]);
});
it("flags commented-out code", () => {
  expect(messages("// const total = price * qty;\n")).toContain(CODE);
});
it("flags commented-out code that starts with a keyword", () => {
  expect(messages("// return value\n")).toContain(CODE);
});
it("flags python comments that end with a brace", () => {
  expect(messages("# data = {\n", "a.py")).toContain(CODE);
});
it("ignores a shebang before one comment line", () => {
  expect(checkComments("#!/usr/bin/env bash\n# why\necho hi\n", "a.sh")).toEqual([]);
});
it("allows an eslint directive with a reason", () => {
  const text = "// eslint-disable-next-line no-console -- CLI output\nconsole.log(1);\n";
  expect(checkComments(text, "a.ts")).toEqual([]);
});
it("does not read comment markers inside strings", () => {
  expect(checkComments('const url = "http://a.b"; const c = "/* x */";\n', "a.ts")).toEqual([]);
});
it("names the file and line", () => {
  expect(checkComments("a\n// one\n// two\n", "dir/a.ts")[0]).toMatch(/^dir\/a\.ts:3:/);
});
it("does not read quotes inside regex literals", () => {
  const text = "const a = /`[^`]+`/g;\n/**\n * Two lines.\n */\n";
  expect(messages(text)).toContain(TOO_LONG);
});
it("skips generated files and folders", () => {
  expect(isChecked("packages/core/src/db/schema.gen.ts")).toBe(false);
  expect(isChecked("src/generated/api.ts")).toBe(false);
  expect(isChecked("packages/core/src/db/database.ts")).toBe(true);
});
