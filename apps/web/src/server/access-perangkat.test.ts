import { expect, it } from "vitest";

import { FEATURES } from "../lib/features";
import { allowed } from "./access";
import type { Grants } from "./permissions";

it("keeps the devices' outages for a Developer, whatever a role holds", () => {
  const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
  expect(allowed("SITE_SUPERVISOR", all, "GET", "/api/device-outages")).toBe(false);
  expect(allowed("DEVELOPER", {}, "GET", "/api/device-outages")).toBe(true);
});

it("keeps the pictures of failed face scans for a Developer, whatever a role holds", () => {
  const all: Grants = Object.fromEntries(FEATURES.map((f) => [f.code, "EDIT"]));
  for (const path of ["/api/face-failures", "/api/face-failures/1-gate-NO_FACE.jpg"]) {
    expect(allowed("SITE_SUPERVISOR", all, "GET", path)).toBe(false);
    expect(allowed("GATE_KEEPER", all, "GET", path)).toBe(false);
    expect(allowed("DEVELOPER", {}, "GET", path)).toBe(true);
  }
});
