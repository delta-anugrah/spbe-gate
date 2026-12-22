import { describe, expect, it } from "vitest";

import type { Vehicle } from "./api";
import {
  ownerOf,
  type ReaderForm,
  readerInput,
  repeatedAntennas,
  secondsAgo,
  tagPlate,
} from "./rfid";

const FORM: ReaderForm = {
  name: " Reader gate ",
  driver: "uhf_tcp",
  host: "192.168.2.116",
  port: "49152",
  enabled: true,
  antennas: [
    { antenna: "1", lane_id: "0190f000-0000-7000-8000-000000000001", min_rssi: "-65" },
    { antenna: "4", lane_id: "", min_rssi: "-70" },
  ],
};

describe("readerInput", () => {
  it("turns the typed form into what the edge saves, the desk as no lane", () => {
    expect(readerInput(FORM)).toEqual({
      name: "Reader gate",
      driver: "uhf_tcp",
      host: "192.168.2.116",
      port: 49152,
      enabled: true,
      antennas: [
        { antenna: 1, lane_id: "0190f000-0000-7000-8000-000000000001", min_rssi: -65 },
        { antenna: 4, lane_id: null, min_rssi: -70 },
      ],
    });
  });

  it("saves nothing the edge would refuse", () => {
    const twice = [...FORM.antennas, { antenna: "1", lane_id: "", min_rssi: "-60" }];
    expect(readerInput({ ...FORM, port: "70000" })).toBeNull();
    expect(readerInput({ ...FORM, name: "ab" })).toBeNull();
    expect(readerInput({ ...FORM, antennas: twice })).toBeNull();
    expect(readerInput({ ...FORM, antennas: [{ antenna: "1", lane_id: "", min_rssi: "5" }] })).toBe(
      null,
    );
  });
});

const vehicle = (plate: string, tags: { epc: string; status: string }[]): Vehicle => ({
  id: plate,
  plate,
  plate_key: plate,
  type: "SKID_TANK",
  company_code: "TRP-001",
  company_name: "PT Uji",
  status: "ACTIVE",
  kir_valid_until: null,
  capacity: null,
  tags: tags.map((t) => ({ ...t, side: null })),
});

describe("RFID helpers", () => {
  it("finds the antennas set twice on one reader", () => {
    expect(repeatedAntennas([{ antenna: 1 }, { antenna: 2 }, { antenna: 1 }])).toEqual([1]);
    expect(repeatedAntennas([{ antenna: 1 }, { antenna: 4 }])).toEqual([]);
  });

  it("counts whole seconds since a read, never below zero", () => {
    const now = Date.parse("2026-12-15T03:00:10Z");
    expect(secondsAgo("2026-12-15T03:00:07.400Z", now)).toBe(2);
    expect(secondsAgo("2026-12-15T03:00:11Z", now)).toBe(0);
  });

  it("names the vehicle a tag is active on, not one it was revoked from", () => {
    const vehicles = [
      vehicle("B 1 A", [{ epc: "E2AA", status: "REVOKED" }]),
      vehicle("B 2 B", [{ epc: "E2AA", status: "ACTIVE" }]),
    ];
    expect(ownerOf(vehicles, "E2AA")?.plate).toBe("B 2 B");
    expect(ownerOf(vehicles, "E2BB")).toBeUndefined();
  });

  it("gives a read tag its vehicle's plate, says when that vehicle is blocked, null when unregistered", () => {
    const vehicles = [
      vehicle("B 1 A", [{ epc: "E2AA", status: "ACTIVE" }]),
      { ...vehicle("B 2 B", [{ epc: "E2BB", status: "ACTIVE" }]), status: "BLOCKED" as const },
    ];
    expect(tagPlate(vehicles, "E2AA")).toEqual({ plate: "B 1 A", blocked: false });
    expect(tagPlate(vehicles, "E2BB")).toEqual({ plate: "B 2 B", blocked: true });
    expect(tagPlate(vehicles, "E2CC")).toBeNull();
  });
});
