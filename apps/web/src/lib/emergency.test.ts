import { describe, expect, it } from "vitest";

import type { LoopView } from "./barrier";
import { withoutLoop } from "./emergency";

const loop = (lane: string, sensor: boolean): LoopView => ({
  lane,
  module: "relay-wifi",
  loop_input: 1,
  sensor,
  state: "clear",
  unreadable: false,
  since: null,
});

describe("withoutLoop", () => {
  it("is true when any lane of the portal has no loop wired, as the edge's io.blind()", () => {
    expect(withoutLoop(["IN-1", "OUT-1"], [loop("IN-1", false), loop("OUT-1", true)])).toBe(true);
    expect(withoutLoop(["IN-1", "OUT-1"], [loop("IN-1", true), loop("OUT-1", true)])).toBe(false);
    expect(withoutLoop(["IN-1"], [loop("IN-1", false)])).toBe(true);
    expect(withoutLoop(["IN-1"], [])).toBe(true); // not listed: asked twice, the safe side
  });
});
