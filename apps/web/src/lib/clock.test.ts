import { describe, expect, it } from "vitest";

import { localMinute } from "./clock";

describe("now for a datetime-local field", () => {
  it("is the wall clock of the runtime's own zone, to the minute", () => {
    const at = new Date("2026-12-17T16:59:42Z");
    const wall = new Date(at.getTime() - at.getTimezoneOffset() * 60_000)
      .toISOString()
      .slice(0, 16);
    expect(localMinute({ now: () => at })).toBe(wall);
  });
});
