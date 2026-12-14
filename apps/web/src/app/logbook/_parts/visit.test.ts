import { describe, expect, it } from "vitest";

import { durationMinutes, visitStatus, visitSummary } from "./visit";

const NOW = new Date("2026-12-14T05:00:00Z");

describe("visitStatus", () => {
  it("is the visit's state once its last pass ended", () => {
    expect(visitStatus({ state: "IN_SITE", passing: false })).toBe("IN_SITE");
    expect(visitStatus({ state: "COMPLETED", passing: false })).toBe("COMPLETED");
    expect(visitStatus({ state: "CANCELLED", passing: false })).toBe("CANCELLED");
  });

  it("waits to pass while the barrier is open, in or out, but a cancelled visit stays cancelled", () => {
    expect(visitStatus({ state: "IN_SITE", passing: true })).toBe("PASSING");
    expect(visitStatus({ state: "COMPLETED", passing: true })).toBe("PASSING");
    expect(visitStatus({ state: "CANCELLED", passing: true })).toBe("CANCELLED");
  });
});

describe("durationMinutes", () => {
  it("counts from entry to exit", () => {
    const v = { gate_in_at: "2026-12-14T01:00:00Z", gate_out_at: "2026-12-14T02:35:59Z" };
    expect(durationMinutes(v, NOW)).toBe(95);
  });

  it("counts to now while inside", () => {
    expect(durationMinutes({ gate_in_at: "2026-12-14T04:30:00Z", gate_out_at: null }, NOW)).toBe(
      30,
    );
  });

  it("is never below zero when a clock runs behind", () => {
    expect(durationMinutes({ gate_in_at: "2026-12-14T05:01:00Z", gate_out_at: null }, NOW)).toBe(0);
  });
});

describe("visitSummary", () => {
  it("counts visits, those inside and those done", () => {
    const states = ["IN_SITE", "IN_SITE", "COMPLETED", "CANCELLED"] as const;
    expect(visitSummary(states.map((state) => ({ state })))).toEqual({
      visits: 4,
      inside: 2,
      done: 1,
    });
  });
});
