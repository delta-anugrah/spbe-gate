import { describe, expect, it } from "vitest";

import { allowed, heldGrants } from "./access";
import type { Grants } from "./permissions";

const GATE_KEEPER: Grants = { gate: "EDIT", "gate-langsung": "EDIT" };

describe("the demo gate while the real one is on (live_gate)", () => {
  it("refuses the simulation's writes on the real gate, not only the demo gate's page", () => {
    const live = heldGrants(GATE_KEEPER, new Set(["gate"])); // live_gate on: the demo gate is off
    const post = (role: string, grants: Grants, action: string) =>
      allowed(role, grants, "POST", `/api/lanes/IN-1/${action}`);
    for (const action of ["arrive", "rfid", "plate", "plate-photo"]) {
      expect(post("GATE_KEEPER", live, action), action).toBe(false);
      expect(allowed("GATE_KEEPER", live, "POST", `/api/v1/lanes/IN-1/${action}`)).toBe(false);
      expect(post("GATE_KEEPER", GATE_KEEPER, action), action).toBe(true); // the demo gate, live_gate off
      expect(post("DEVELOPER", live, action), action).toBe(true); // Uji Gate
    }
    for (const action of [
      "leave",
      "reset",
      "checklist",
      "override",
      "document",
      "pick-vehicle",
      "to-exit",
      "skip-rest",
    ])
      expect(post("GATE_KEEPER", live, action), action).toBe(true);
  });
});
