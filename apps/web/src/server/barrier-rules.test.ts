import { describe, expect, it } from "vitest";

import { rulesIn } from "./barrier-rules";

describe("rulesIn", () => {
  it("takes one of both, left or right for each vehicle type", () => {
    const rules = { SKID_TANK: "left", AGENT_TRUCK: "both" };
    expect(rulesIn.parse(rules)).toEqual(rules);
  });

  it("refuses a choice it does not know or a missing type", () => {
    expect(rulesIn.safeParse({ SKID_TANK: "middle", AGENT_TRUCK: "both" }).success).toBe(false);
    expect(rulesIn.safeParse({ SKID_TANK: "both" }).success).toBe(false);
  });
});
