import { describe, expect, it } from "vitest";

import { MESSAGES } from "../i18n/messages";
import { type CaptureProgress, failHint, guideShare } from "./face-guide";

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

describe("face guide ring", () => {
  const capture = (photos: number): CaptureProgress => ({ needed: 5, photos, hint: null });

  it("fills with the photos, and is full once a face is ready", () => {
    expect(guideShare(capture(0), false)).toBe(0);
    expect(guideShare(capture(3), false)).toBeCloseTo(0.6);
    expect(guideShare(capture(5), false)).toBe(1);
    expect(guideShare(null, true)).toBe(1);
    expect(guideShare(null, false)).toBe(0);
  });
});
