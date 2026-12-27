import { describe, expect, it } from "vitest";

import type { Vehicle } from "./api";
import { ApiError } from "./call";
import {
  channelMhz,
  ELECTRON_DEFAULTS,
  formOfReader,
  networkInput,
  ownerOf,
  readerActionFailure,
  readerAt,
  type ReaderForm,
  readerInput,
  repeatedAntennas,
  type RfidReader,
  rssiText,
  secondsAgo,
  strengthLevel,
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
  power_dbm: "30",
  beep: true,
  freq_min_ch: "0",
  freq_max_ch: "11",
  scan_s: "0.3",
  strength_window_s: "2",
};

describe("readerInput", () => {
  it("turns the typed form into what the edge saves, the desk as no lane", () => {
    expect(readerInput(FORM)).toEqual({
      name: "Reader gate",
      driver: "uhf_tcp",
      host: "192.168.2.116",
      port: 49152,
      enabled: true,
      ...ELECTRON_DEFAULTS,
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

  it("takes the Electron settings in range, the scan time in tenths of a second", () => {
    const set = { ...FORM, driver: "electron_tcp" as const, scan_s: "25.5", power_dbm: "0" };
    expect(readerInput(set)).toMatchObject({ scan_time: 255, power_dbm: 0, beep: true });
    expect(readerInput({ ...set, freq_min_ch: "5", freq_max_ch: "5" })).toMatchObject({
      freq_min_ch: 5,
      freq_max_ch: 5,
    });
    expect(readerInput({ ...set, strength_window_s: "0.5" })?.strength_window_s).toBe(0.5);
  });

  it("refuses an Electron setting out of range or a lowest frequency above the highest", () => {
    for (const bad of [
      { power_dbm: "31" },
      { freq_min_ch: "6", freq_max_ch: "5" },
      { freq_max_ch: "12" },
      { scan_s: "0.2" },
      { scan_s: "25.6" },
      { scan_s: "0.35" },
      { scan_s: "" },
      { strength_window_s: "0.4" },
      { strength_window_s: "10.5" },
      { strength_window_s: "" },
    ])
      expect(readerInput({ ...FORM, ...bad })).toBeNull();
  });

  it("reads a stored reader back into the form, and saves it again at another address", () => {
    const stored: RfidReader = {
      ...ELECTRON_DEFAULTS,
      id: "r1",
      code: "RFID-001",
      name: "Gate",
      driver: "electron_tcp",
      host: "10.43.0.20",
      port: 6000,
      enabled: true,
      scan_time: 10,
      antennas: [{ antenna: 1, lane_id: null, lane_code: null, min_rssi: -65 }],
    };
    expect(formOfReader(stored)).toMatchObject({ scan_s: "1", power_dbm: "30", port: "6000" });
    expect(readerInput(formOfReader(stored))).toEqual(readerAt(stored, "10.43.0.20", 6000));
    expect(readerAt(stored, "10.43.0.21", 6001)).toMatchObject({
      host: "10.43.0.21",
      port: 6001,
      antennas: [{ antenna: 1, lane_id: null, min_rssi: -65 }],
    });
  });
});

describe("Electron reader helpers", () => {
  it("names the strength band at its edges", () => {
    expect([0, 39, 40, 79, 80, 100].map(strengthLevel)).toEqual([
      "weak",
      "weak",
      "medium",
      "medium",
      "strong",
      "strong",
    ]);
  });

  it("shows the dBm only when the reader sends one", () => {
    expect(rssiText(-62)).toBe("-62 dBm");
    expect(rssiText(null)).toBeNull();
  });

  it("gives each frequency channel its MHz", () => {
    expect(channelMhz(0)).toBe(920.125);
    expect(channelMhz(11)).toBe(922.875);
  });

  it("names why a reader action failed by its status, nothing for any other", () => {
    expect(readerActionFailure(new ApiError(404, "X"))).toBe("notFound");
    expect(readerActionFailure(new ApiError(409, "X"))).toBe("notElectron");
    expect(readerActionFailure(new ApiError(503, "X"))).toBe("offline");
    expect(readerActionFailure(new ApiError(500, "X"))).toBeNull();
    expect(readerActionFailure(new Error("down"))).toBeNull();
  });

  it("sends a network change only with three IPv4 addresses and a port", () => {
    const net = {
      ip: " 10.43.0.21 ",
      netmask: "255.255.255.0",
      gateway: "10.43.0.1",
      port: "6000",
    };
    expect(networkInput(net)).toEqual({
      ip: "10.43.0.21",
      netmask: "255.255.255.0",
      gateway: "10.43.0.1",
      port: 6000,
    });
    expect(networkInput({ ...net, ip: "10.43.0.256" })).toBeNull();
    expect(networkInput({ ...net, gateway: "" })).toBeNull();
    expect(networkInput({ ...net, port: "0" })).toBeNull();
  });
});

const vehicle = (plate: string, tags: { epc: string; status: string }[]): Vehicle => ({
  id: plate,
  created_at: "2026-12-01T02:00:00Z",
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
