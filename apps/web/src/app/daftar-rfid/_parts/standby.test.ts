import { describe, expect, it } from "vitest";

import type { Vehicle } from "@/lib/api";
import type { ReaderLive, RfidReader } from "@/lib/rfid";

import { arrivals, detected, nextStep, stillHere, untagged } from "./standby";

const reader = (code: string, enabled: boolean, lanes: (string | null)[]): RfidReader =>
  ({
    code,
    name: `Reader ${code}`,
    enabled,
    antennas: lanes.map((lane_code, i) => ({ antenna: i + 1, lane_code })),
  }) as unknown as RfidReader;
const read = (epc: string, antenna: number, rssi: number) =>
  ({ epc, antenna, rssi, count: 1, first: "", last: "" }) as const;
const live = (code: string, reads: ReturnType<typeof read>[]): ReaderLive => ({
  code,
  connected: true,
  error: null,
  reads,
});
const truck = (id: string, tags: { epc: string; status: string }[], status = "ACTIVE") =>
  ({ id, plate: id, status, tags }) as unknown as Vehicle;

const READERS = [reader("RFID-001", true, ["IN-1", "OUT-1"]), reader("RFID-002", false, [null])];

describe("Daftar RFID's standby", () => {
  it("takes every enabled reader at once, each tag once at its strongest read, with its lane", () => {
    const found = detected(
      [
        live("RFID-001", [read("AA", 1, -60), read("BB", 2, -50)]),
        live("RFID-001", [read("AA", 2, -40)]),
        live("RFID-002", [read("CC", 1, -30)]), // disabled: never counts
      ],
      READERS,
      [truck("D 1", [{ epc: "BB", status: "ACTIVE" }])],
    );
    expect(found.map((d) => [d.epc, d.lane, d.owner?.plate])).toEqual([
      ["AA", "OUT-1", undefined],
      ["BB", "OUT-1", "D 1"],
    ]);
  });

  it("counts only tags that came after standby started and were not set aside", () => {
    const now = detected([live("RFID-001", [read("AA", 1, -60), read("BB", 1, -60)])], READERS, []);
    expect(arrivals(now, new Set(["AA"]), new Set()).map((d) => d.epc)).toEqual(["BB"]);
    expect(arrivals(now, new Set(["AA"]), new Set(["BB"]))).toEqual([]);
  });

  it("forgets a tag taken away, so held up again it counts as new", () => {
    const set = new Set(["AA", "BB"]);
    expect([...stillHere(set, new Set(["BB"]))]).toEqual(["BB"]);
    expect(stillHere(set, new Set(["AA", "BB", "CC"]))).toBe(set);
  });

  it("waits, confirms one free tag, names a taken one, and refuses to guess between several", () => {
    const [free, taken] = detected(
      [live("RFID-001", [read("AA", 1, -60), read("BB", 1, -60)])],
      READERS,
      [truck("D 1", [{ epc: "BB", status: "ACTIVE" }])],
    ) as [never, never];
    expect(nextStep([]).kind).toBe("wait");
    expect(nextStep([free]).kind).toBe("confirm");
    expect(nextStep([taken]).kind).toBe("taken");
    expect(nextStep([free, taken]).kind).toBe("many");
  });

  it("offers only active vehicles with fewer than two active tags", () => {
    const list = untagged([
      truck("A", []),
      truck("B", [{ epc: "X", status: "ACTIVE" }]),
      truck("C", [{ epc: "Y", status: "REPLACED" }]),
      truck("D", [], "BLOCKED"),
      truck("E", [
        { epc: "P", status: "ACTIVE" },
        { epc: "Q", status: "ACTIVE" },
      ]),
    ]);
    expect(list.map((v) => v.id)).toEqual(["A", "B", "C"]);
  });
});
