import "server-only";

import type { Pool } from "pg";
import { z } from "zod";

import type { EditableSwitches, GateSwitches } from "../lib/gate-settings";
import { inTx, type Queryable } from "./db";
import { clearGrantsCache } from "./permissions";
import { audit } from "./roles";

/** The cloud's "Daftar dari tablet" (migration 0028): the master inbox stores it, Setelan Gate only shows it. */
export const TABLET_REGISTER = "tablet_register";

// gate_settings' keys a Developer saves (migrations 0006, 0007, 0015, 0016, 0017, 0018, 0021, 0028, 0039); the edge reads them at each vehicle's arrival
export const SWITCHES = [
  "doc_check",
  "cargo_check",
  "exit_check",
  "kir_check",
  "tag_check",
  "exit_plate_check",
  "live_gate",
  "voice_rfid",
  "voice_plate",
  "voice_doc",
  "voice_face",
  "voice_gate",
  "voice_apd",
  "voice_facility",
  "voice_plate_spell",
  "plate_from_rfid",
  "event_log",
  // SOP-OPS-002 (migration 0016), each off until the Developer switches it on
  "manager_hold",
  "facility_check",
  "crew_check",
  "sop_exit",
  "gi_cloud",
] as const;

export const switchesIn = z.object({
  doc_check: z.boolean(),
  cargo_check: z.boolean(),
  exit_check: z.boolean(),
  kir_check: z.boolean(),
  tag_check: z.boolean(),
  exit_plate_check: z.boolean(),
  live_gate: z.boolean(),
  voice_rfid: z.boolean(),
  voice_plate: z.boolean(),
  voice_doc: z.boolean(),
  voice_face: z.boolean(),
  voice_gate: z.boolean(),
  voice_apd: z.boolean(),
  voice_facility: z.boolean(),
  voice_plate_spell: z.boolean(),
  plate_from_rfid: z.boolean(),
  event_log: z.boolean(),
  manager_hold: z.boolean(),
  facility_check: z.boolean(),
  crew_check: z.boolean(),
  sop_exit: z.boolean(),
  gi_cloud: z.boolean(),
});

/** The Developer's switches and the cloud's tablet_register; a key with no row is off (the gate alone). */
export async function gateSwitches(q: Queryable): Promise<GateSwitches> {
  const sql = "SELECT key FROM gate_settings WHERE enabled";
  const on = new Set((await q.query<{ key: string }>(sql)).rows.map((row) => row.key));
  const keys = [...SWITCHES, TABLET_REGISTER];
  return Object.fromEntries(keys.map((key) => [key, on.has(key)])) as GateSwitches;
}

/** Whether the cloud opened registration from the tablet (Daftar Baru, reason-free manual SPA/LO). */
export async function tabletRegister(q: Queryable): Promise<boolean> {
  const sql = "SELECT enabled FROM gate_settings WHERE key = $1";
  return (await q.query<{ enabled: boolean }>(sql, [TABLET_REGISTER])).rows[0]?.enabled === true;
}

/** Saves every Developer switch at once and audits what changed; the next vehicle at the gate follows it. tablet_register is the cloud's: never written here. */
export async function saveGateSwitches(
  pool: Pool,
  by: string,
  next: EditableSwitches,
): Promise<void> {
  await inTx(pool, async (tx) => {
    const before = await gateSwitches(tx);
    const sql = `INSERT INTO gate_settings (key, enabled, updated_at, updated_by)
                 VALUES ($1, $2, now(), $3)
                 ON CONFLICT (key) DO UPDATE
                 SET enabled = EXCLUDED.enabled, updated_at = now(), updated_by = EXCLUDED.updated_by`;
    const changed = SWITCHES.filter((key) => before[key] !== next[key]);
    for (const key of changed) await tx.query(sql, [key, next[key], by]);
    if (changed.length > 0) {
      const detail = Object.fromEntries(changed.map((key) => [key, next[key]]));
      await audit(tx, by, "GATE_SETTINGS", detail);
    }
  });
  clearGrantsCache(); // three switches also switch their pages off (page-settings.ts)
}
