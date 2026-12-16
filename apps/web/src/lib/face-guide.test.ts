import { describe, expect, it } from "vitest";

import { type CaptureProgress, guideShare, turnsDone } from "./face-guide";

const capture = (over: Partial<CaptureProgress>): CaptureProgress => ({
  turns: ["LEFT", "RIGHT"],
  needed: 5,
  photos: 0,
  step: "FRONT",
  hint: null,
  ...over,
});

describe("face guide ring", () => {
  it("fills with the frontal photos first, then a share for each head turn done", () => {
    expect(guideShare(capture({}), false)).toBe(0);
    expect(guideShare(capture({ photos: 3 }), false)).toBeCloseTo(0.36);
    expect(guideShare(capture({ photos: 5, step: "LEFT" }), false)).toBeCloseTo(0.6);
    expect(guideShare(capture({ photos: 5, step: "RIGHT" }), false)).toBeCloseTo(0.8);
    expect(guideShare(capture({ turns: ["RIGHT", "LEFT"], photos: 5, step: "RIGHT" }), false)).toBe(
      0.6,
    );
  });

  it("fills with the photos alone when the edge asks no turns, and is full once a face is ready", () => {
    expect(guideShare(capture({ turns: [], photos: 5 }), false)).toBe(1);
    expect(guideShare(null, true)).toBe(1);
    expect(guideShare(null, false)).toBe(0);
  });

  it("counts the head turns done: none on the frontal photos, one when the edge asks the second", () => {
    expect(turnsDone(capture({ photos: 3 }))).toBe(0);
    expect(turnsDone(capture({ photos: 5, step: "LEFT" }))).toBe(0);
    expect(turnsDone(capture({ photos: 5, step: "RIGHT" }))).toBe(1);
    expect(turnsDone(capture({ turns: ["RIGHT", "LEFT"], photos: 5, step: "LEFT" }))).toBe(1);
  });
});
