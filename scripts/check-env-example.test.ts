import { expect, it } from "vitest";
import { compareEnvKeys, readEnvKeys } from "./check-env-example.mjs";

const SCHEMA_KEYS = ["APP_ENV", "LOG_LEVEL"];

it("reads keys and skips comments and blank lines", () => {
  expect(readEnvKeys("# note\n\nAPP_ENV=local\n  LOG_LEVEL=info\n")).toEqual([
    "APP_ENV",
    "LOG_LEVEL",
  ]);
});
it("fails when a schema key is missing from the file", () => {
  expect(compareEnvKeys(SCHEMA_KEYS, ["APP_ENV"])).toEqual({ missing: ["LOG_LEVEL"], extra: [] });
});
it("fails on an extra key", () => {
  expect(compareEnvKeys(SCHEMA_KEYS, [...SCHEMA_KEYS, "OLD_KEY"])).toEqual({
    missing: [],
    extra: ["OLD_KEY"],
  });
});
it("passes on an exact match", () => {
  expect(compareEnvKeys(SCHEMA_KEYS, ["LOG_LEVEL", "APP_ENV"])).toEqual({ missing: [], extra: [] });
});
