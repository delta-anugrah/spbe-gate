import { hash } from "@node-rs/argon2";
import { newId, systemClock } from "@spbe-gate/core";

import type { Staff, StaffRole } from "../lib/api";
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
export type Pass = { attempt: string; visit: string; plate: string };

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

/** A new vehicle let in at IN-1 at `at`, as the lane writes it: the attempt that passed and the visit inside. */
export async function passIn(flow: Flow, at: string): Promise<Pass> {
  const vehicle = await createVehicle(db(), { plate: `T ${unique()}`, ...KIND[flow] }, testPlates);
  const attempt = newId();
  const visit = newId();
  const attemptSql = `INSERT INTO attempts (id, lane_id, started_at, ended_at, outcome, vehicle_id)
    SELECT $1, id, $2, $2, 'PASSED', $3 FROM lanes WHERE code = 'IN-1'`;
  await db().query(attemptSql, [attempt, at, vehicle.id]);
  const visitSql = `INSERT INTO visits (id, site_id, flow, vehicle_id, in_attempt_id, gate_in_at, state)
    SELECT $1, site_id, $2, $3, $4, $5, 'IN_SITE' FROM lanes WHERE code = 'IN-1'`;
  await db().query(visitSql, [visit, flow, vehicle.id, attempt, at]);
  return { attempt, visit, plate: vehicle.plate };
}

/** A STATE_CHANGE of the pass to `to`, as the lane logs it. */
export async function step(attempt: string, to: string, at: string): Promise<void> {
  const sql = `INSERT INTO gate_events (id, attempt_id, lane_id, type, payload, ts)
    SELECT $1, id, lane_id, 'STATE_CHANGE', $3, $4 FROM attempts WHERE id = $2`;
  await db().query(sql, [newId(), attempt, JSON.stringify({ to }), at]);
}
