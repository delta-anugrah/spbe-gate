import { describe, expect, it } from "vitest";

import type { Vehicle } from "@/lib/api";
import type { ReaderLive, RfidReader } from "@/lib/rfid";

import { freeSides, onlySide } from "../../../lib/rfid";
import { arrivals, detected, nextStep, sideOf, stillHere, untagged } from "./standby";

const reader = (code: string, enabled: boolean, lanes: (string | null)[]): RfidReader =>
  ({
    code,
    name: `Reader ${code}`,
    enabled,
    antennas: lanes.map((lane_code, i) => ({ antenna: i + 1, lane_code })),
  }) as unknown as RfidReader;
const read = (epc: string, antenna: number, strength: number) =>
  ({ epc, antenna, strength, rssi: null, count: 1, first: "", last: "" }) as const;
const live = (code: string, reads: ReturnType<typeof read>[]): ReaderLive => ({
  code,
  connected: true,
  error: null,
  reads,
  firmware: null,
  power_dbm: null,
});
type TestTag = { epc: string; status: string; side?: string | null };
const truck = (id: string, tags: TestTag[], status = "ACTIVE") =>
  ({ id, plate: id, status, tags }) as unknown as Vehicle;

const READERS = [reader("RFID-001", true, ["IN-1", "OUT-1"]), reader("RFID-002", false, [null])];

describe("Daftar RFID's standby", () => {
  it("takes every enabled reader at once, each tag once at its strongest read, with its lane", () => {
    const found = detected(
      [
        live("RFID-001", [read("AA", 1, 40), read("BB", 2, 50)]),
        live("RFID-001", [read("AA", 2, 90)]),
        live("RFID-002", [read("CC", 1, 100)]), // disabled: never counts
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
    const now = detected([live("RFID-001", [read("AA", 1, 40), read("BB", 1, 40)])], READERS, []);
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
      [live("RFID-001", [read("AA", 1, 40), read("BB", 1, 40)])],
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

  it("offers only the sides no active tag holds, and preselects the one left", () => {
    const sopir = { epc: "X", status: "ACTIVE", side: "SOPIR" };
    const oldOne = { epc: "Y", status: "ACTIVE", side: null }; // before sides: takes none
    const lostKenek = { epc: "Z", status: "LOST", side: "KENEK" };
    expect(freeSides(truck("A", []))).toEqual(["SOPIR", "KENEK"]);
    expect(freeSides(truck("B", [sopir, lostKenek]))).toEqual(["KENEK"]);
    expect(onlySide(truck("B", [sopir]))).toBe("KENEK");
    expect(freeSides(truck("C", [oldOne]))).toEqual(["SOPIR", "KENEK"]);
    expect(onlySide(truck("C", [oldOne]))).toBe("");
  });

  it("names the side of a read tag on its vehicle, none for an unknown tag", () => {
    const owner = truck("D 1", [
      { epc: "BB", status: "ACTIVE", side: "KENEK" },
      { epc: "CC", status: "ACTIVE", side: null },
    ]);
    const found = detected(
      [live("RFID-001", [read("AA", 1, 40), read("BB", 1, 40), read("CC", 1, 40)])],
      READERS,
      [owner],
    );
    expect(found.map(sideOf)).toEqual([null, "KENEK", null]);
    expect(found.map((d) => d.owner?.plate)).toEqual([undefined, "D 1", "D 1"]);
  });
});
