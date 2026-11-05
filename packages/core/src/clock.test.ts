// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { fixedClock, systemClock } from "./clock.js";

describe("clock", () => {
  it("returns the fixed UTC instant", () => {
    expect(fixedClock("2026-01-01T00:00:00Z").now().toISOString()).toBe("2026-01-01T00:00:00.000Z");
  });
  it("rejects non-UTC timestamps", () => {
    expect(() => fixedClock("2026-01-01T07:00:00+07:00")).toThrow("UTC");
  });
  it("system clock returns a Date", () => {
    expect(systemClock.now()).toBeInstanceOf(Date);
  });
});
