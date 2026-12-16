import { describe, expect, it } from "vitest";

import { dayBounds, localDate, localTime, wholeDays } from "./days";

describe("a day in a time zone", () => {
  it("runs a WIB day from 17:00 UTC the day before", () => {
    expect(dayBounds("2026-01-02", "Asia/Jakarta")).toEqual([
      "2026-01-01T17:00:00.000Z",
      "2026-01-02T17:00:00.000Z",
    ]);
  });

  it("has 23 hours on the day the clocks go forward", () => {
    expect(dayBounds("2026-03-29", "Europe/Berlin")).toEqual([
      "2026-03-28T23:00:00.000Z",
      "2026-03-29T22:00:00.000Z",
    ]);
  });

  it("spans a document's whole days in the site's zone, not WIB", () => {
    expect(wholeDays("2026-01-02", "2026-01-03", "Asia/Makassar")).toEqual([
      "2026-01-01T16:00:00.000Z",
      "2026-01-03T15:59:59.000Z",
    ]);
  });

  it("names the local date of an instant", () => {
    expect(localDate(new Date("2026-01-01T16:59:00Z"), "Asia/Jakarta")).toBe("2026-01-01");
    expect(localDate(new Date("2026-01-01T17:01:00Z"), "Asia/Jakarta")).toBe("2026-01-02");
  });

  it("names the local wall time of an instant, 24-hour", () => {
    expect(localTime(new Date("2026-01-01T16:59:00Z"), "Asia/Jakarta")).toBe("23:59");
    expect(localTime(new Date("2026-01-01T17:04:00Z"), "Asia/Makassar")).toBe("01:04");
  });
});
