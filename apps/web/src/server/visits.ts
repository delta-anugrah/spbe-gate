import "server-only";

import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

import { type Clock, newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Visit } from "../lib/api";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { safeText } from "./text";

const LIMIT = {
  visits: 200,
  levelPct: 100,
  pressureKgcm2: 50,
  tempMinC: -20,
  tempMaxC: 80,
  sampleKg: 100, // one filled cylinder on the scale
  samples: 100,
  nameMin: 2,
  nameMax: 120,
  signatureBytes: 200_000, // a signature pad PNG is ~10-30 kB
  signatureChars: 400_000,
};
const PNG_URL = "data:image/png;base64,";
const PNG_MAGIC = Buffer.from("89504e470d0a1a0a", "hex");
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;
const BASE64_BLOCK = 4;
const ISO_DATE = 10; // YYYY-MM-DD

export const visitsQuery = z.object({
  state: z.enum(["IN_SITE", "COMPLETED", "CANCELLED", "ALL"]).default("IN_SITE"),
  flow: z.enum(["RECEIVING", "DISPATCH"]).optional(),
});
export const readingIn = z.object({
  phase: z.enum(["START", "END"]),
  level_pct: z.number().min(0).max(LIMIT.levelPct),
  pressure_kgcm2: z.number().min(0).max(LIMIT.pressureKgcm2),
  temp_c: z.number().min(LIMIT.tempMinC).max(LIMIT.tempMaxC),
});
const sample = z.object({
  weight_kg: z.number().positive().max(LIMIT.sampleKg),
  leak_ok: z.boolean(),
});
export const qcIn = z.object({
  samples: z.array(sample).min(1).max(LIMIT.samples),
  agent_rep_name: safeText(z.string().trim().min(LIMIT.nameMin).max(LIMIT.nameMax)),
  signature_png: z.string().max(LIMIT.signatureChars), // data:image/png;base64,...
});
type Flow = "RECEIVING" | "DISPATCH";
/** Where the signature PNGs go, and the clock that dates their folder. */
export type Files = { dataDir: string; clock: Clock };
type By = { by: string }; // the staff who records it (users.id), as the proxy says

const VISITS = `
  SELECT vi.id, vi.flow, vi.state, ve.plate_display AS plate, ve.type AS vehicle_type,
         COALESCE(co.name, '') AS company, d.number AS document, d.qty::float8 AS document_qty,
         d.uom, cr.name AS crew, to_json(vi.gate_in_at) #>> '{}' AS gate_in_at,
         to_json(vi.gate_out_at) #>> '{}' AS gate_out_at, vi.flags,
         COALESCE((SELECT json_agg(json_build_object('phase', u.phase, 'level_pct', u.level_pct,
                     'pressure_kgcm2', u.pressure_kgcm2, 'temp_c', u.temp_c, 'ts', u.ts) ORDER BY u.ts)
                   FROM unloading_params u WHERE u.visit_id = vi.id), '[]') AS unloading,
         (SELECT json_build_object('samples', q.samples, 'agent_rep_name', q.agent_rep_name,
                                   'at', q.created_at)
          FROM qc_samplings q WHERE q.visit_id = vi.id LIMIT 1) AS qc,
         (SELECT json_build_object('kind', t.kind, 'qty', t.qty::float8, 'uom', t.uom,
                                   'qty_document', t.qty_document::float8, 'variance', t.variance::float8)
          FROM transactions t WHERE t.visit_id = vi.id LIMIT 1) AS "transaction"
  FROM visits vi
  JOIN vehicles ve ON ve.id = vi.vehicle_id
  LEFT JOIN companies co ON co.id = ve.company_id
  LEFT JOIN documents d ON d.id = vi.document_id
  LEFT JOIN crews cr ON cr.id = vi.crew_id`;

/** Vehicles inside by default, newest first. */
export async function listVisits(
  q: Queryable,
  filter: z.infer<typeof visitsQuery>,
): Promise<Visit[]> {
  const sql = `${VISITS} WHERE vi.deleted_at IS NULL AND ($1 = 'ALL' OR vi.state = $1)
    AND ($2::text IS NULL OR vi.flow = $2) ORDER BY vi.gate_in_at DESC LIMIT $3`;
  return (await q.query<Visit>(sql, [filter.state, filter.flow ?? null, LIMIT.visits])).rows;
}

export async function visitsById(q: Queryable, ids: string[]): Promise<Visit[]> {
  return (await q.query<Visit>(`${VISITS} WHERE vi.id = ANY($1::uuid[])`, [ids])).rows;
}

async function one(q: Queryable, id: string): Promise<Visit> {
  const [visit] = await visitsById(q, [id]);
  if (visit === undefined) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_VISIT");
  return visit;
}

/** The visit, locked for the record, still in site and of the flow the record belongs to. */
async function inside(tx: PoolClient, id: string, flow: Flow): Promise<void> {
  const sql = "SELECT state, flow FROM visits WHERE id = $1 AND deleted_at IS NULL FOR UPDATE";
  const [visit] = (await tx.query<{ state: string; flow: string }>(sql, [id])).rows;
  if (visit === undefined) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_VISIT");
  if (visit.state !== "IN_SITE") throw new Problem(HTTP.CONFLICT, "VISIT_CLOSED");
  if (visit.flow !== flow) throw new Problem(HTTP.CONFLICT, `NOT_${flow}`);
}

/** A skid tank reading before (START) or after (END) unloading, typed from the gauges (ATG in phase 3); each phase once, as the logbook keeps what was entered. */
export async function recordUnloading(
  pool: Pool,
  id: string,
  reading: z.infer<typeof readingIn> & By,
): Promise<Visit> {
  await inTx(pool, async (tx) => {
    await inside(tx, id, "RECEIVING");
    const sql = "SELECT phase FROM unloading_params WHERE visit_id = $1";
    const done = new Set((await tx.query<{ phase: string }>(sql, [id])).rows.map((r) => r.phase));
    if (done.has(reading.phase)) throw new Problem(HTTP.CONFLICT, "ALREADY_RECORDED");
    if (reading.phase === "END" && !done.has("START"))
      throw new Problem(HTTP.CONFLICT, "START_FIRST");
    const insert = `INSERT INTO unloading_params
      (id, visit_id, phase, level_pct, pressure_kgcm2, temp_c, source, ts, user_id)
      VALUES ($1, $2, $3, $4, $5, $6, 'MANUAL', now(), $7)`;
    const values = [reading.phase, reading.level_pct, reading.pressure_kgcm2, reading.temp_c];
    await tx.query(insert, [newId(), id, ...values, reading.by]);
  });
  return one(pool, id);
}

/** The signature pad PNG: a data URL of strict base64, a PNG, not too large; 422 BAD_SIGNATURE otherwise. */
function signature(dataUrl: string): Buffer {
  const b64 = dataUrl.startsWith(PNG_URL) ? dataUrl.slice(PNG_URL.length) : "";
  const strict = BASE64.test(b64) && b64.length % BASE64_BLOCK === 0;
  const png = strict ? Buffer.from(b64, "base64") : Buffer.alloc(0);
  if (png.length > LIMIT.signatureBytes || !png.subarray(0, PNG_MAGIC.length).equals(PNG_MAGIC))
    throw new Problem(HTTP.UNPROCESSABLE, "BAD_SIGNATURE");
  return png;
}

/** The PNG under the data dir; its path relative to it is the signature_ref (OQ #15). */
async function saveSignature(files: Files, png: Buffer): Promise<string> {
  const day = files.clock.now().toISOString().slice(0, ISO_DATE).replaceAll("-", "/");
  const ref = `signatures/${day}/${newId()}.png`;
  const path = join(files.dataDir, ref);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, png);
  return ref;
}

/** An agent truck QC sampling: weighed cylinders, the leak test, the signature of the agent. */
export async function recordQc(
  pool: Pool,
  id: string,
  qc: z.infer<typeof qcIn> & By,
  files: Files,
): Promise<Visit> {
  const png = signature(qc.signature_png);
  await inTx(pool, async (tx) => {
    await inside(tx, id, "DISPATCH");
    const taken = "SELECT 1 FROM qc_samplings WHERE visit_id = $1";
    if ((await tx.query(taken, [id])).rowCount)
      throw new Problem(HTTP.CONFLICT, "ALREADY_RECORDED");
    const insert = `INSERT INTO qc_samplings
      (id, visit_id, samples, agent_rep_name, signature_ref, user_id)
      VALUES ($1, $2, $3, $4, $5, $6)`;
    const ref = await saveSignature(files, png);
    const values = [JSON.stringify(qc.samples), qc.agent_rep_name, ref, qc.by];
    await tx.query(insert, [newId(), id, ...values]);
  });
  return one(pool, id);
}
