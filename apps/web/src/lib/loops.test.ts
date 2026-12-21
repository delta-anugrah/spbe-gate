import { describe, expect, it } from "vitest";

import type { LoopView } from "./barrier";
import { changesIn, lookOf, type Seen } from "./loops";

const T1 = "2026-12-21T05:00:00.000Z";
const T2 = "2026-12-21T05:00:05.000Z";
const NOW = "2026-12-21T05:01:00.000Z";

const loop = (over: Partial<LoopView>): LoopView => ({
  lane: "IN-1",
  module: "esp32",
  loop_input: 1,
  sensor: true,
  state: "clear",
  unreadable: false,
  since: T1,
  ...over,
});

describe("lookOf", () => {
  it("reads no sensor, a failed read, no read yet, then the state", () => {
    expect(lookOf(loop({ sensor: false, state: null }))).toBe("none");
    expect(lookOf(loop({ unreadable: true, state: "occupied" }))).toBe("unreadable");
    expect(lookOf(loop({ state: null, since: null }))).toBe("waiting");
    expect(lookOf(loop({ state: "occupied" }))).toBe("occupied");
  });
});

describe("changesIn", () => {
  it("dates a loop change by the edge and a read failure by when it was seen", () => {
    const seen: Seen = new Map();
    expect(changesIn([loop({})], seen, NOW)).toEqual([{ lane: "IN-1", look: "clear", at: T1 }]);
    expect(changesIn([loop({})], seen, NOW)).toEqual([]); // nothing moved
    const on = loop({ state: "occupied", since: T2 });
    expect(changesIn([on], seen, NOW)).toEqual([{ lane: "IN-1", look: "occupied", at: T2 }]);
    const lost = loop({ state: "occupied", since: T2, unreadable: true });
    expect(changesIn([lost], seen, NOW)).toEqual([{ lane: "IN-1", look: "unreadable", at: NOW }]);
    expect(changesIn([on], seen, NOW)).toEqual([{ lane: "IN-1", look: "occupied", at: NOW }]); // back
  });

  it("leaves out a lane with no loop detector", () => {
    expect(changesIn([loop({ sensor: false, since: null })], new Map(), NOW)).toEqual([]);
  });
});
