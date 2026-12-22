import { describe, expect, it } from "vitest";

import { MESSAGES } from "../i18n/messages";
import { type CaptureProgress, failHint, guideShare, turnsDone } from "./face-guide";

describe("failHint", () => {
  it("gives a failed check's hint, none on a match", () => {
    expect(failHint("DARK", false)).toBe("DARK");
    expect(failHint("DARK", true)).toBeNull();
    expect(failHint(null, false)).toBeNull();
  });

  it("gives none for an older edge that sends no hint", () => {
    expect(failHint(undefined, false)).toBeNull();
  });

  it("has a Penyebab line and a text for every hint code the edge sends", () => {
    const reasons: Record<string, string> = MESSAGES.id.reasons;
    expect(reasons.cause).toBe("Penyebab: {text}");
    for (const code of ["TOO_SMALL", "YAW", "DARK", "BRIGHT", "BLUR", "NO_FACE"])
      expect(reasons[code]).toBeTruthy();
  });
});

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
