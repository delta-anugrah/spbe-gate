import { describe, expect, it } from "vitest";

import { addDays, addMonths, clampDay, inRange, isDay, monthGrid, weekEdge } from "./calendar";

describe("the calendar's date math", () => {
  it("knows a real day", () => {
    expect(isDay("2026-12-16")).toBe(true);
    expect(isDay("2026-02-30")).toBe(false);
    expect(isDay("")).toBe(false);
  });

  it("adds days across a month and a year", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });

  it("adds months, keeping the day or the month's last", () => {
    expect(addMonths("2026-01-31", 1)).toBe("2026-02-28");
    expect(addMonths("2028-01-31", 1)).toBe("2028-02-29");
    expect(addMonths("2026-12-16", 1)).toBe("2027-01-16");
    expect(addMonths("2026-01-15", -1)).toBe("2025-12-15");
  });

  it("shows six weeks from the Monday on or before the 1st", () => {
    const grid = monthGrid("2026-12-16"); // 1 Dec 2026 is a Tuesday
    expect(grid).toHaveLength(42);
    expect(grid[0]).toBe("2026-11-30");
    expect(grid[1]).toBe("2026-12-01");
    expect(monthGrid("2026-06-10")[0]).toBe("2026-06-01"); // a Monday
  });

  it("finds the week's Monday and Sunday", () => {
    expect(weekEdge("2026-12-16", "start")).toBe("2026-12-14");
    expect(weekEdge("2026-12-16", "end")).toBe("2026-12-20");
    expect(weekEdge("2026-12-20", "start")).toBe("2026-12-14");
  });

  it("keeps a day inside min and max", () => {
    expect(inRange("2026-12-16", "2026-12-16", "")).toBe(true);
    expect(inRange("2026-12-15", "2026-12-16")).toBe(false);
    expect(clampDay("2026-12-01", "2026-12-10", "2026-12-20")).toBe("2026-12-10");
    expect(clampDay("2026-12-31", undefined, "2026-12-20")).toBe("2026-12-20");
  });
});
