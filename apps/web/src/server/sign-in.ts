import "server-only";

import { hash, verify } from "@node-rs/argon2";
import { loadProcessConfig, newId, systemClock } from "@spbe-gate/core";
import type { Pool } from "pg";
import { z } from "zod";

import type { Staff } from "../lib/api";
import { createFailureLimit } from "./failure-limit";
import { HTTP, Problem } from "./http";
import { IN_SERVICE, STAFF_FIELDS } from "./staff";

export const PIN = /^\d{4,8}$/;
export const CODE_MAX = 20;
const CODE_FAILS = 5;
const IP_FAILS = 20;
const FAIL_WINDOW_MS = 60_000; // 1 minute
const IP_MAX = 64;
const NO_IP = "";
const FIRST_KEEPER = "SPV-001"; // the code it always had: issued before the two roles (migration 0022)

export const loginIn = z.object({
  code: z.string().trim().toUpperCase().min(1).max(CODE_MAX),
  pin: z.string().regex(PIN),
});
type LoginIn = z.infer<typeof loginIn>;

const window = { windowMs: FAIL_WINDOW_MS, clock: systemClock };
const codeFails = createFailureLimit({ limit: CODE_FAILS, ...window });
const ipFails = createFailureLimit({ limit: IP_FAILS, ...window });
let decoy: Promise<string> | undefined; // an unknown code costs as much time as a wrong PIN

const FIRST = `INSERT INTO users (id, code, name, role, pin_hash)
  VALUES ($1, $2, 'Gate Keeper', 'GATE_KEEPER', $3)
  ON CONFLICT (code) DO UPDATE SET role = 'GATE_KEEPER', pin_hash = EXCLUDED.pin_hash,
    deleted_at = NULL, updated_at = now()
  WHERE users.role = 'GATE_KEEPER'`; // an SPV-001 moved to another role is never touched

/** The first gate keeper (SPV-001) from SUPERVISOR_PIN, while the edge has no gate keeper in service. */
async function ensureKeeper(pool: Pool): Promise<void> {
  const pin = loadProcessConfig().SUPERVISOR_PIN;
  if (!pin) return;
  const sql = "SELECT 1 FROM users WHERE role = 'GATE_KEEPER' AND deleted_at IS NULL LIMIT 1";
  if ((await pool.query(sql)).rowCount) return;
  await pool.query(FIRST, [newId(), FIRST_KEEPER, await hash(pin)]);
}

/** The client address the reverse proxy appended last; undefined without a proxy, where the header is the client's own. */
export function clientIp(req: Request): string | undefined {
  return (
    req.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim().slice(0, IP_MAX) || undefined
  );
}

/** The staff with this code and PIN, else 401 WRONG_PIN; 429 TOO_MANY_TRIES after 5 wrong per code or 20 per IP in 1 minute. */
export async function signIn(pool: Pool, input: LoginIn, ip?: string): Promise<Staff> {
  const ipKey = ip ?? NO_IP;
  if (codeFails.blocked(input.code) || (ip !== undefined && ipFails.blocked(ipKey)))
    throw new Problem(HTTP.TOO_MANY, "TOO_MANY_TRIES");
  // counted before the await, so parallel guesses cannot all pass the check above
  codeFails.fail(input.code);
  if (ip !== undefined) ipFails.fail(ipKey);
  const staff = await check(pool, input).catch((error: unknown) => {
    codeFails.forgive(input.code);
    if (ip !== undefined) ipFails.forgive(ipKey);
    throw error;
  });
  if (staff === undefined) throw new Problem(HTTP.UNAUTHORIZED, "WRONG_PIN");
  codeFails.clear(input.code);
  if (ip !== undefined) ipFails.forgive(ipKey);
  return staff;
}

async function check(pool: Pool, input: LoginIn): Promise<Staff | undefined> {
  await ensureKeeper(pool);
  const sql = `SELECT ${STAFF_FIELDS}, pin_hash FROM users WHERE code = $1 AND ${IN_SERVICE}`;
  const [row] = (await pool.query<Staff & { pin_hash: string }>(sql, [input.code])).rows;
  decoy ??= hash("decoy-pin");
  const ok = await verify(row?.pin_hash ?? (await decoy), input.pin);
  return row && ok ? { id: row.id, code: row.code, name: row.name, role: row.role } : undefined;
}
