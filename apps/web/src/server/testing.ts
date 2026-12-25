import { hash } from "@node-rs/argon2";
import { newId, systemClock } from "@spbe-gate/core";

import type { Staff, StaffRole } from "../lib/api";
import type { PlateTry } from "../lib/plate-checks";
import { db } from "./db";
import { Problem } from "./http";
import type { NormalizePlate } from "./plates";
import { createVehicle } from "./vehicles";

// Test helpers for the *.int.test.ts files (make test-web-db); the app itself never imports them.
const HEX = 8;
const KIND = {
  RECEIVING: { type: "SKID_TANK", company_code: "TRP-001" },
  DISPATCH: { type: "AGENT_TRUCK", company_code: "AGT-001" },
} as const;
type Flow = keyof typeof KIND;
export type Pass = { attempt: string; visit: string; plate: string; vehicle: string };

/** The plate rules are the edge processing service (tested there); here a plate is its text upper-cased, and "-" is none. */
export const testPlates: NormalizePlate = (text) => {
  const display = text.toUpperCase();
  return Promise.resolve(text === "-" ? null : { display, key: display.replaceAll(" ", "") });
};

/** A new staff in service with this PIN, as the staff page saves one. */
export async function newStaff(role: StaffRole, pin: string): Promise<Staff> {
  const staff = { id: newId(), code: `T-${unique()}`, name: "Petugas Uji", role };
  const sql = "INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, $2, $3, $4, $5)";
  await db().query(sql, [staff.id, staff.code, staff.name, staff.role, await hash(pin)]);
  return staff;
}

/** A new AMT of TRP-001 without a face, as the edge's crew registration writes it. */
export async function newCrew(): Promise<string> {
  const id = newId();
  const sql = `INSERT INTO crews (id, code, name, role, company_id)
    SELECT $1, $2, 'Crew Uji', 'AMT', id FROM companies WHERE code = 'TRP-001'`;
  await db().query(sql, [id, `UJI-${unique()}`]);
  return id;
}

/** Hex, new on every call: the test DB lives on between runs. */
export function unique(): string {
  return newId().replaceAll("-", "").slice(-HEX).toUpperCase();
}

export function nowIso(): string {
  return systemClock.now().toISOString();
}

/** [status, reason] of the Problem the work fails with, or else what it gave. */
export async function refusal(work: Promise<unknown>): Promise<unknown> {
  try {
    return await work;
  } catch (error) {
    return error instanceof Problem ? [error.status, error.reason] : error;
  }
}

/** A pass of a new vehicle at `lane` at `at` that became no visit (outcome null: still at the gate); its attempt. */
export async function attemptOnly(
  lane: string,
  at: string,
  outcome: string | null,
): Promise<string> {
  const vehicle = await createVehicle(
    db(),
    { plate: `T ${unique()}`, ...KIND.DISPATCH },
    testPlates,
  );
  return insertAttempt(lane, at, outcome, vehicle.id);
}

async function insertAttempt(
  lane: string,
  at: string,
  outcome: string | null,
  vehicle: string,
): Promise<string> {
  const id = newId();
  const sql = `INSERT INTO attempts (id, lane_id, started_at, ended_at, outcome, vehicle_id)
    SELECT $1, id, $2, CASE WHEN $3::text IS NULL THEN NULL ELSE $2::timestamptz END, $3, $4
    FROM lanes WHERE code = $5`;
  await db().query(sql, [id, at, outcome, vehicle, lane]);
  return id;
}

/** The visit leaves through OUT-1 at `at`, the pass ended with `outcome` (null: the barrier is still open). */
export async function passOut(pass: Pass, at: string, outcome: string | null): Promise<string> {
  const attempt = await insertAttempt("OUT-1", at, outcome, pass.vehicle);
  const sql = `UPDATE visits SET out_attempt_id = $2, gate_out_at = $3, state = 'COMPLETED'
    WHERE id = $1`;
  await db().query(sql, [pass.visit, attempt, at]);
  return attempt;
}

/** A gate keeper's ALLOW of a HOLD on the pass, as the lane records it. */
export async function allowed(attempt: string): Promise<void> {
  const sql = `INSERT INTO overrides (id, attempt_id, hold_code, action, reason)
    VALUES ($1, $2, 'FACE_MISMATCH', 'ALLOW', 'wajah tidak cocok, dicek manual')`;
  await db().query(sql, [newId(), attempt]);
}

/** A new vehicle let in at IN-1 at `at`, as the lane writes it: the attempt (PASSED, or null while the barrier is open) and the visit inside. */
export async function passIn(
  flow: Flow,
  at: string,
  outcome: string | null = "PASSED",
): Promise<Pass> {
  const vehicle = await createVehicle(db(), { plate: `T ${unique()}`, ...KIND[flow] }, testPlates);
  const attempt = await insertAttempt("IN-1", at, outcome, vehicle.id);
  const visit = newId();
  const visitSql = `INSERT INTO visits (id, site_id, flow, vehicle_id, in_attempt_id, gate_in_at, state)
    SELECT $1, site_id, $2, $3, $4, $5, 'IN_SITE' FROM lanes WHERE code = 'IN-1'`;
  await db().query(visitSql, [visit, flow, vehicle.id, attempt, at]);
  return { attempt, visit, plate: vehicle.plate, vehicle: vehicle.id };
}

/** A barrier press by hand at `lane`, outside any pass, as the edge records it (api/barrier.py _record). */
export async function barrierPress(
  lane: string,
  at: string,
  payload: Record<string, string | null>,
): Promise<string> {
  const id = newId();
  const sql = `INSERT INTO gate_events (id, attempt_id, lane_id, type, payload, ts)
    SELECT $1, NULL, id, 'BARRIER', $3, $4 FROM lanes WHERE code = $2`;
  await db().query(sql, [id, lane, JSON.stringify(payload), at]);
  return id;
}

/** An event of the pass, as the lane logs it. */
async function passEvent(attempt: string, type: string, payload: object, at: string) {
  const sql = `INSERT INTO gate_events (id, attempt_id, lane_id, type, payload, ts)
    SELECT $1, id, lane_id, $3, $4, $5 FROM attempts WHERE id = $2`;
  await db().query(sql, [newId(), attempt, type, JSON.stringify(payload), at]);
}

/** A STATE_CHANGE of the pass to `to`. */
export const step = (attempt: string, to: string, at: string): Promise<void> =>
  passEvent(attempt, "STATE_CHANGE", { to }, at);

/** What the plate camera read of a pass its tag named. */
export const plateCheck = (
  attempt: string,
  check: {
    tag: string;
    camera: string | null;
    same: boolean | null;
    claude: boolean;
    tries?: PlateTry[];
  },
  at: string,
): Promise<void> => passEvent(attempt, "ANPR", check, at);
