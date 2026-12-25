import { expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { allowed } from "./access";
import type { Grants } from "./permissions";

it("keeps the devices' outages for a Developer, whatever a role holds", () => {
  const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
  expect(allowed("SITE_SUPERVISOR", all, "GET", "/api/device-outages")).toBe(false);
  expect(allowed("DEVELOPER", {}, "GET", "/api/device-outages")).toBe(true);
});
