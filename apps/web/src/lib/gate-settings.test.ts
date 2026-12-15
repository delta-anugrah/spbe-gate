import { describe, expect, it } from "vitest";

import { type GateSwitches, showFaceScores } from "./gate-settings";

const switches = (live_gate: boolean): GateSwitches => ({
  doc_check: true,
  cargo_check: true,
  exit_check: true,
  kir_check: true,
  tag_check: true,
  live_gate,
});

describe("showFaceScores", () => {
  it("shows the face scores in a demo (Alat gate terpasang off)", () => {
    expect(showFaceScores(switches(false))).toBe(true);
  });

  it("hides them on a real gate and while the switches are not known", () => {
    expect(showFaceScores(switches(true))).toBe(false);
    expect(showFaceScores(null)).toBe(false);
  });
});
