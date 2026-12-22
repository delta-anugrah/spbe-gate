import { describe, expect, it } from "vitest";

import { gbOf, lookOf, mbOf, type RecordingCamera } from "./recording";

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
  it("counts binary megabytes and gigabytes", () => {
    expect(mbOf(3 * 1024 ** 2)).toBe(3);
    expect(gbOf(1024 ** 3 / 2)).toBe(0.5);
  });
});
