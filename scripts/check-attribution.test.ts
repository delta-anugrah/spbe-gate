import { expect, it } from "vitest";
import { findAttribution } from "./check-attribution.mjs";

it("flags co-authored-by claude", () => {
  expect(findAttribution("feat: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>")).toBe(
    "Co-Authored-By: Claude <noreply@anthropic.com>",
  );
});
it("flags the generated-with footer", () => {
  expect(
    findAttribution("🤖 Generated with [Claude Code](https://claude.com/claude-code)"),
  ).not.toBeNull();
});
it("flags claude code in any letter case", () => {
  expect(
    findAttribution("fix: y\n\nco-authored-by: Claude Code <noreply@anthropic.com>"),
  ).not.toBeNull();
});
it("allows the word claude in normal text", () => {
  expect(findAttribution("docs: explain the .claude folder")).toBeNull();
});
