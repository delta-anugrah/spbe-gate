import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { gateSwitches, saveGateSwitches, tabletRegister } from "./gate-settings";
import { newStaff } from "./testing";

afterAll(() => db().end());

const ALL = (on: boolean) => ({
  doc_check: on,
  cargo_check: on,
  exit_check: on,
  kir_check: on,
  tag_check: on,
  exit_plate_check: on,
  live_gate: on,
  voice_rfid: on,
  voice_plate: on,
  voice_doc: on,
  voice_face: on,
  voice_gate: on,
  voice_apd: on,
  voice_facility: on,
  voice_plate_spell: on,
  plate_from_rfid: on,
  manager_hold: on,
  facility_check: on,
  crew_check: on,
  sop_exit: on,
  gi_cloud: on,
  event_log: on,
});
const audits = async (by: string): Promise<object[]> => {
  const sql =
    "SELECT detail FROM audit_akses WHERE \"by\" = $1 AND action = 'GATE_SETTINGS' ORDER BY at";
  return (await db().query<{ detail: object }>(sql, [by])).rows.map((row) => row.detail);
};

describe("Setelan Gate (gate_settings)", () => {
  it("saves every switch, audits only what changed, and reads it back", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    await saveGateSwitches(db(), dev.id, ALL(false));
    const before = (await audits(dev.id)).length;

    await saveGateSwitches(db(), dev.id, { ...ALL(false), exit_check: true });
    expect(await gateSwitches(db())).toEqual({
      ...ALL(false),
      exit_check: true,
      tablet_register: false,
    });
    await saveGateSwitches(db(), dev.id, { ...ALL(false), exit_check: true }); // no change, no audit
    await saveGateSwitches(db(), dev.id, ALL(false));

    expect((await audits(dev.id)).slice(before)).toEqual([
      { exit_check: true },
      { exit_check: false },
    ]);
    expect(await gateSwitches(db())).toEqual({ ...ALL(false), tablet_register: false });
  });

  it("saves event_log, off without a row", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    await db().query("DELETE FROM gate_settings WHERE key = 'event_log'");
    expect((await gateSwitches(db())).event_log).toBe(false);
    await saveGateSwitches(db(), dev.id, { ...ALL(false), event_log: true });
    expect((await gateSwitches(db())).event_log).toBe(true);
    await saveGateSwitches(db(), dev.id, ALL(false));
    expect((await audits(dev.id)).at(-1)).toEqual({ event_log: false });
  });

  it("reads the cloud's tablet_register and never writes it from a Developer save", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const set =
      "INSERT INTO gate_settings (key, enabled) VALUES ('tablet_register', true) ON CONFLICT (key) DO UPDATE SET enabled = true";
    await db().query(set);
    try {
      await saveGateSwitches(db(), dev.id, ALL(false));
      expect(await tabletRegister(db())).toBe(true);
      expect((await gateSwitches(db())).tablet_register).toBe(true);
    } finally {
      await db().query("DELETE FROM gate_settings WHERE key = 'tablet_register'");
    }
    expect(await tabletRegister(db())).toBe(false);
  });
});
