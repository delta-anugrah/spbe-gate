import { describe, expect, it } from "vitest";

import { gbOf, lengthOf, lookOf, mbOf, type RecordingCamera } from "./recording";

const cam = (over: Partial<RecordingCamera>): RecordingCamera => ({
  id: "0190f000-0000-7000-8000-000000000001",
  code: "ANPR-001",
  name: "Plat masuk",
  lane: "IN-1",
  enabled: true,
  recording: true,
  active: true,
  newest: null,
  bytes: 0,
  ...over,
});

describe("lookOf", () => {
  it("reads the switch first, then whether the recorder writes", () => {
    expect(lookOf(cam({ recording: false, active: true }))).toBe("off");
    expect(lookOf(cam({ active: false }))).toBe("idle");
    expect(lookOf(cam({}))).toBe("on");
  });
});

describe("sizes", () => {
  it("counts decimal megabytes and gigabytes, as the recorder's limit does", () => {
    expect(mbOf(3_000_000)).toBe(3);
    expect(gbOf(100 * 1_000_000_000)).toBe(100);
  });

  it("names a file's length in minutes only when it is whole minutes", () => {
    expect(lengthOf(30)).toEqual({ n: 30, unit: "second" });
    expect(lengthOf(60)).toEqual({ n: 1, unit: "minute" });
    expect(lengthOf(90)).toEqual({ n: 90, unit: "second" });
    expect(lengthOf(600)).toEqual({ n: 10, unit: "minute" });
  });
});
