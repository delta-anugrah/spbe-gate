import { describe, expect, it } from "vitest";

import { showFaceScores } from "./gate-settings";

describe("showFaceScores", () => {
  it("shows the face scores to a Developer only", () => {
    expect(showFaceScores({ role: "DEVELOPER" })).toBe(true);
    expect(showFaceScores({ role: "GATE_KEEPER" })).toBe(false);
  });

  it("hides them while who signed in is not known", () => {
    expect(showFaceScores(null)).toBe(false);
  });
});
