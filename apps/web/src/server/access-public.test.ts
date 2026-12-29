import { expect, it } from "vitest";

import { isPublic } from "./access";

it("answers the ping that times the WiFi before a sign-in, and no other new path", () => {
  expect(isPublic("/api/ping")).toBe(true);
  expect(isPublic("/api/ping/x")).toBe(false);
  expect(isPublic("/api/health")).toBe(false);
});
