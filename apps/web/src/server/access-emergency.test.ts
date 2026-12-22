import { describe, expect, it } from "vitest";

import { allowed } from "./access";
import type { Actions, Grants } from "./permissions";

// the gate keeper's seed (migration 0005); barrier_emergency comes from role_actions
const KEEPER: Grants = { gate: "EDIT", "gate-langsung": "EDIT", logbook: "VIEW" };

describe("Palang Darurat (the gate's barrier_emergency)", () => {
  it("gives Palang Darurat only with the gate's barrier_emergency, and never Perangkat's relay tests", () => {
    const EMERGENCY = "/api/io/barriers/IN-1/emergency";
    const keeper = (actions: Actions, path: string, method = "POST") =>
      allowed({ role: "GATE_KEEPER", actions }, KEEPER, method, path);
    const held: Actions = { gate: ["barrier_emergency"], "gate-langsung": ["barrier_emergency"] };
    expect(keeper(held, EMERGENCY)).toBe(true);
    expect(keeper({ "gate-langsung": ["barrier_emergency"] }, EMERGENCY)).toBe(true);
    expect(keeper({}, EMERGENCY)).toBe(false); // EDIT on the gate alone gives no action
    expect(keeper({}, "/api/io/barriers", "GET")).toBe(true); // the dialog's portals and hold
    expect(keeper({}, "/api/io/loops", "GET")).toBe(true);
    for (const path of ["/api/io/barriers/IN-1/close", "/api/io/barriers/IN-1/open"])
      expect(keeper(held, path), path).toBe(false); // Perangkat's, Developer-only
    expect(keeper(held, "/api/io/barriers/IN-1/emergency/x")).toBe(false);
    const viewer = { role: "SECURITY", actions: held };
    expect(allowed(viewer, { logbook: "VIEW" }, "POST", EMERGENCY)).toBe(false); // the action without the gate
    expect(allowed("DEVELOPER", {}, "POST", EMERGENCY)).toBe(true);
  });
});
