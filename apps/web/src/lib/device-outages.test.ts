import { describe, expect, it } from "vitest";

import { lengthOf, stateOf } from "./device-outages";

describe("lengthOf", () => {
  it.each([
    [0, "seconds", 0, 0],
    [59, "seconds", 59, 0],
    [60, "minutes", 1, 0],
    [5400, "hours", 1, 30],
    [86_399, "hours", 23, 59],
    [100_800, "days", 1, 4],
  ])("%i seconds is %s %i, %i", (seconds, unit, count, rest) => {
    expect(lengthOf(seconds)).toEqual({ unit, count, rest });
  });
});

describe("stateOf", () => {
  it("tells a device still down from one back up and one taken off the list", () => {
    const up = "2026-12-25T03:00:00Z";
    expect(stateOf({ up: null, removed: false })).toBe("ongoing");
    expect(stateOf({ up, removed: false })).toBe("back");
    expect(stateOf({ up, removed: true })).toBe("removed");
  });
});
