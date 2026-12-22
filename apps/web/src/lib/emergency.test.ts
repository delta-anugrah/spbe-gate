import { describe, expect, it } from "vitest";

import { emergencySchema, type LoopView } from "./barrier";
import { emergencyReason, unsafeReason, withoutLoop } from "./emergency";

const label = (p: string) => `label:${p}`;
const loop = (lane: string, sensor: boolean): LoopView => ({
  lane,
  module: "relay-wifi",
  loop_input: 1,
  sensor,
  state: "clear",
  unreadable: false,
  since: null,
});

describe("emergencyReason", () => {
  it("is none until a reason is picked", () => {
    expect(emergencyReason(null, "anything", label)).toBeNull();
  });

  it("sends a preset's own words", () => {
    expect(emergencyReason("evacuation", "", label)).toBe("label:evacuation");
  });

  it("sends Lainnya's typed text once it is clear and at most 500 characters", () => {
    expect(emergencyReason("other", "", label)).toBeNull();
    expect(emergencyReason("other", "aa", label)).toBeNull();
    expect(emergencyReason("other", "x".repeat(250) + "y".repeat(251), label)).toBeNull();
    expect(emergencyReason("other", "  Uji palang  ", label)).toBe("Uji palang");
  });

  it("sends no typed text the edge would refuse (UNSAFE_TEXT), and says why", () => {
    for (const c of ["<", ">", '"', "'", "&", "`"]) {
      expect(emergencyReason("other", `api di pos${c}gate`, label), c).toBeNull();
      expect(unsafeReason(`api${c}`), c).toBe(true);
    }
    expect(unsafeReason("Kebakaran di pos / gate (darurat)")).toBe(false);
    expect(emergencyReason("other", "Kebakaran di pos / gate", label)).toBe(
      "Kebakaran di pos / gate",
    );
  });
});

describe("emergencySchema", () => {
  it("refuses an unsafe reason as the edge does, and trims it", () => {
    const input = { action: "open", which: "both" } as const;
    expect(emergencySchema.safeParse({ ...input, reason: "Ma'ruf lapor api" }).success).toBe(false);
    expect(emergencySchema.parse({ ...input, reason: "  Uji palang  " }).reason).toBe("Uji palang");
  });
});

describe("withoutLoop", () => {
  it("is true when any lane of the portal has no loop wired, as the edge's io.blind()", () => {
    expect(withoutLoop(["IN-1", "OUT-1"], [loop("IN-1", false), loop("OUT-1", true)])).toBe(true);
    expect(withoutLoop(["IN-1", "OUT-1"], [loop("IN-1", true), loop("OUT-1", true)])).toBe(false);
    expect(withoutLoop(["IN-1"], [loop("IN-1", false)])).toBe(true);
    expect(withoutLoop(["IN-1"], [])).toBe(true); // not listed: asked twice, the safe side
  });
});
