import { afterAll, describe, expect, it } from "vitest";

import { ELECTRON_DEFAULTS } from "../lib/rfid";
import { db } from "./db";
import { createReader, deleteReader, readerIn, rfidSetup, updateReader } from "./rfid-readers";
import { newStaff, refusal, unique } from "./testing";

afterAll(() => db().end());

const reader = (name: string, lane: string | null) => ({
  name,
  driver: "sim" as const,
  host: "127.0.0.1",
  port: 1,
  enabled: true,
  ...ELECTRON_DEFAULTS,
  antennas: [
    { antenna: 1, lane_id: lane, min_rssi: -65 },
    { antenna: 4, lane_id: null, min_rssi: -70 },
  ],
});

describe("Reader RFID (rfid_readers, rfid_antennas)", () => {
  it("saves a reader with the next code and its antennas, then lists it with their lanes", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const { lanes } = await rfidSetup(db());
    const laneIn = lanes.find((l) => l.code === "IN-1");

    const saved = await createReader(db(), dev.id, reader(`Gate ${unique()}`, laneIn?.id ?? null));
    const { readers } = await rfidSetup(db());

    expect(saved.code).toMatch(/^RFID-\d{3,}$/);
    expect(saved.antennas).toEqual([
      { antenna: 1, lane_id: laneIn?.id, lane_code: "IN-1", min_rssi: -65 },
      { antenna: 4, lane_id: null, lane_code: null, min_rssi: -70 },
    ]);
    expect(readers).toContainEqual(saved);
  });

  it("replaces the antennas on a save, refuses a lane that is not one, and deletes softly", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const saved = await createReader(db(), dev.id, reader(`Desk ${unique()}`, null));
    const unknown = "0190f000-0000-7000-8000-00000000dead";

    const moved = await updateReader(db(), dev.id, saved.id, {
      ...reader(saved.name, null),
      antennas: [{ antenna: 2, lane_id: null, min_rssi: -60 }],
    });
    const refused = await refusal(
      updateReader(db(), dev.id, saved.id, reader(saved.name, unknown)),
    );
    await deleteReader(db(), dev.id, saved.id);

    expect(moved.antennas.map((a) => a.antenna)).toEqual([2]);
    expect(refused).toEqual([422, "UNKNOWN_LANE"]);
    expect((await rfidSetup(db())).readers.map((r) => r.id)).not.toContain(saved.id);
    expect(await refusal(deleteReader(db(), dev.id, saved.id))).toEqual([
      404,
      "RFID_READER_NOT_FOUND",
    ]);
  });

  it("refuses a reader with no antenna: it would never move the gate", () => {
    expect(readerIn.safeParse({ ...reader("Gate", null), antennas: [] }).success).toBe(false);
    expect(readerIn.safeParse(reader("Gate", null)).success).toBe(true);
  });

  it("stores an Electron reader's settings and gives them back", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const settings = {
      power_dbm: 26,
      beep: false,
      freq_min_ch: 3,
      freq_max_ch: 3,
      scan_time: 10,
      strength_window_s: 1.5,
    };
    const input = { ...reader(`Electron ${unique()}`, null), driver: "electron_tcp" as const };
    const saved = await createReader(db(), dev.id, { ...input, ...settings });
    const edited = await updateReader(db(), dev.id, saved.id, { ...input, power_dbm: 30 });

    expect(saved).toMatchObject({ driver: "electron_tcp", ...settings });
    expect(edited).toMatchObject({ ...ELECTRON_DEFAULTS, power_dbm: 30 });
    await deleteReader(db(), dev.id, saved.id);
  });

  it("refuses an Electron setting the reader would not take", () => {
    const ok = { ...reader("Gate", null), driver: "electron_tcp" as const };
    expect(readerIn.safeParse(ok).success).toBe(true);
    for (const bad of [
      { driver: "grit" },
      { power_dbm: 31 },
      { power_dbm: 12.5 },
      { freq_min_ch: 6, freq_max_ch: 5 },
      { freq_max_ch: 12 },
      { scan_time: 2 },
      { scan_time: 256 },
      { strength_window_s: 0.4 },
      { strength_window_s: 10.1 },
      { beep: "yes" },
    ])
      expect(readerIn.safeParse({ ...ok, ...bad }).success).toBe(false);
  });
});
