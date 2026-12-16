import { describe, expect, it } from "vitest";

import { type BarrierRelay, portalNumber, portals } from "./barrier";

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

describe("portalNumber", () => {
  it("is the lanes' shared number, else null", () => {
    expect(portalNumber(["IN-1", "OUT-1"])).toBe("1");
    expect(portalNumber(["IN-1", "OUT-2"])).toBeNull();
  });
});
