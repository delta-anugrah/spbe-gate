import { describe, expect, it } from "vitest";

import {
  barrierActions,
  type BarrierRelay,
  emergencySchema,
  noCloseRelay,
  portalNumber,
  portals,
  relayDraft,
  relayInput,
  sharedClose,
} from "./barrier";

const relay = (
  lane: string,
  coils: number[],
  close: number[],
  module = "relay-wifi",
): BarrierRelay => ({
  lane,
  module,
  driver: "esp32_http",
  coils,
  close_coils: close,
  ok: true,
  relays: "0000",
  emergency: { held: false, since: null },
  holdable: close.length > 0,
});

describe("portals", () => {
  it("joins IN and OUT lanes on the same relays into one row", () => {
    const rows = portals([relay("IN-1", [1, 3], [2, 4]), relay("OUT-1", [1, 3], [2, 4])]);
    expect(rows).toHaveLength(1);
    expect(rows[0]!.lanes).toEqual(["IN-1", "OUT-1"]);
  });

  it("keeps lanes apart on other relays or another module", () => {
    const rows = portals([
      relay("IN-1", [1], []),
      relay("OUT-1", [2], []),
      relay("IN-2", [1], [], "io-2"),
    ]);
    expect(rows.map((r) => r.lanes)).toEqual([["IN-1"], ["OUT-1"], ["IN-2"]]);
  });
});

describe("portals' emergency hold", () => {
  it("is held when any of its lanes is", () => {
    const out = {
      ...relay("OUT-1", [1, 3], [2, 4]),
      emergency: { held: true, since: "2026-12-22T01:00:00Z" },
    };
    const [row] = portals([relay("IN-1", [1, 3], [2, 4]), out]);
    expect(row!.emergency).toEqual({ held: true, since: "2026-12-22T01:00:00Z" });
  });
});

describe("barrierActions", () => {
  it("gives each barrier and both their raise and lower, a shared lower once, one barrier two", () => {
    expect(barrierActions(relay("IN-1", [1, 3], [2, 4])).map((a) => a.label)).toEqual([
      "left_up",
      "left_down",
      "right_up",
      "right_down",
      "both_up",
      "both_down",
    ]);
    expect(barrierActions(relay("IN-1", [2, 4], [3, 3])).map((a) => a.label)).toEqual([
      "left_up",
      "right_up",
      "both_up",
      "both_down",
    ]);
    expect(barrierActions(relay("IN-1", [1], [])).map((a) => a.label)).toEqual(["raise", "lower"]);
  });

  it("greys a lowering with no relay", () => {
    const [up, down] = barrierActions(relay("IN-1", [1], []));
    expect(noCloseRelay(relay("IN-1", [1], []), down!)).toBe(true);
    expect(noCloseRelay(relay("IN-1", [1], []), up!)).toBe(false);
    expect(noCloseRelay(relay("IN-1", [1], [2]), down!)).toBe(false);
  });
});

describe("emergencySchema", () => {
  it("takes a reason of 2 to 500 characters and the edge's actions only", () => {
    const ok = { action: "open", which: "both", reason: "Evakuasi / kebakaran" };
    expect(emergencySchema.safeParse(ok).success).toBe(true);
    expect(emergencySchema.safeParse({ ...ok, reason: " " }).success).toBe(false);
    expect(emergencySchema.safeParse({ ...ok, reason: "x".repeat(501) }).success).toBe(false);
    expect(emergencySchema.safeParse({ ...ok, action: "pulse" }).success).toBe(false);
  });
});

describe("portalNumber", () => {
  it("is the lanes' shared number, else null", () => {
    expect(portalNumber(["IN-1", "OUT-1"])).toBe("1");
    expect(portalNumber(["IN-1", "OUT-2"])).toBeNull();
  });
});

describe("relayInput", () => {
  it("reads Vicki's board: 2 up 1, 4 up 2, 3 lowers both", () => {
    expect(relayInput({ up: ["2", "4"], down: ["3", "3"] })).toEqual({
      coils: [2, 4],
      close_coils: [3, 3],
    });
    expect(sharedClose(relay("IN-1", [2, 4], [3, 3]))).toBe(true);
    expect(sharedClose(relay("IN-1", [1, 3], [2, 4]))).toBe(false);
  });

  it("takes no lower relays when every lower field is empty", () => {
    expect(relayInput({ up: [" 1 "], down: [""] })).toEqual({ coils: [1], close_coils: [] });
  });

  it("refuses a missing raise, a half-filled lower or a non-number", () => {
    expect(relayInput({ up: ["2", ""], down: ["", ""] })).toBeNull();
    expect(relayInput({ up: ["2", "4"], down: ["3", ""] })).toBeNull();
    expect(relayInput({ up: ["2", "x"], down: ["", ""] })).toBeNull();
    expect(relayInput({ up: ["-1"], down: [""] })).toBeNull();
  });

  it("starts from the relays the edge has", () => {
    expect(relayDraft(relay("IN-1", [1, 3], []))).toEqual({ up: ["1", "3"], down: ["", ""] });
  });
});
