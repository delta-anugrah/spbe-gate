import "server-only";

import { hash, verify } from "@node-rs/argon2";
import { loadProcessConfig, newId, systemClock } from "@spbe-gate/core";
import type { Pool } from "pg";
import { z } from "zod";

import type { Staff } from "../lib/api";
import { createRateLimiter } from "../platform/rate-limit";
import { HTTP, Problem } from "./http";
import { IN_SERVICE, STAFF_FIELDS } from "./staff";

export const PIN = /^\d{6,8}$/;
const CODE_MAX = 20;
const TRIES = 5;
const TRY_WINDOW_MS = 300_000; // 5 minutes
const FIRST_SUPERVISOR = "SPV-001";

export const loginIn = z.object({
  code: z.string().trim().toUpperCase().min(1).max(CODE_MAX),
  pin: z.string().regex(PIN),
});
type LoginIn = z.infer<typeof loginIn>;

const tries = createRateLimiter({ limit: TRIES, windowMs: TRY_WINDOW_MS, clock: systemClock });
let decoy: Promise<string> | undefined; // an unknown code costs as much time as a wrong PIN

const FIRST = `INSERT INTO users (id, code, name, role, pin_hash)
  VALUES ($1, $2, 'Supervisor', 'SITE_SUPERVISOR', $3)
  ON CONFLICT (code) DO UPDATE SET role = 'SITE_SUPERVISOR', pin_hash = EXCLUDED.pin_hash,
    deleted_at = NULL, updated_at = now()`;

/** The first supervisor (SPV-001) from SUPERVISOR_PIN, while the edge has no supervisor in service. */
async function ensureSupervisor(pool: Pool): Promise<void> {
  const pin = loadProcessConfig().SUPERVISOR_PIN;
  if (!pin) return;
  const sql = "SELECT 1 FROM users WHERE role = 'SITE_SUPERVISOR' AND deleted_at IS NULL LIMIT 1";
  if ((await pool.query(sql)).rowCount) return;
  await pool.query(FIRST, [newId(), FIRST_SUPERVISOR, await hash(pin)]);
}

/** The staff with this code and PIN; 401 WRONG_PIN for any other pair, 429 TOO_MANY_TRIES past 5 tries in 5 minutes. */
export async function signIn(pool: Pool, input: LoginIn): Promise<Staff> {
  if (!tries.allow(input.code)) throw new Problem(HTTP.TOO_MANY, "TOO_MANY_TRIES");
  await ensureSupervisor(pool);
  const sql = `SELECT ${STAFF_FIELDS}, pin_hash FROM users WHERE code = $1 AND ${IN_SERVICE}`;
  const [row] = (await pool.query<Staff & { pin_hash: string }>(sql, [input.code])).rows;
  decoy ??= hash("decoy-pin");
  const ok = await verify(row?.pin_hash ?? (await decoy), input.pin);
  if (row === undefined || !ok) throw new Problem(HTTP.UNAUTHORIZED, "WRONG_PIN");
  return { id: row.id, code: row.code, name: row.name, role: row.role };
}
