import "server-only";

import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Staff } from "../lib/api";
import { REASON_MIN } from "../lib/reason-min";
import { BAST_PHOTOS_MAX, type Holder } from "../lib/sop";
import { agenGi, type GiAnswer } from "./agen";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import { DEVELOPER } from "./permissions";
import { audit } from "./roles";
import { loginIn, signIn } from "./sign-in";
import { IN_SERVICE } from "./staff";
import { cloudText } from "./text";
import type { Files } from "./visits";

// SOP-OPS-002 (docs/FLOW-GATE.md, Alur SOP): who may do what on the one tablet, each by its own code and PIN
export const MANAGER = "SITE_SUPERVISOR"; // shown as "Manager SPBE" (migration 0016)
export const KEPALA_REGU = "KEPALA_REGU";
export const PETUGAS_ADMINISTRASI = "PETUGAS_ADMINISTRASI";
export const GATE_KEEPER = "GATE_KEEPER";
/** The roles an account may hold on top of its own (users.extra_roles, its CHECK in migration 0016). */
export const EXTRA_ROLES = [GATE_KEEPER, KEPALA_REGU, MANAGER, PETUGAS_ADMINISTRASI] as const;

const LIMIT = {
  number: 64,
  signers: 140,
  reasonMin: REASON_MIN,
  reasonMax: 500,
  kg: 100_000, // a skid tank carries ~15 t: anything past this is a typo
  photoBytes: 2_000_000, // a tablet JPEG at 0.8 quality is ~200-600 kB
  photoChars: 2_700_000,
  photos: BAST_PHOTOS_MAX,
  photosChars: 9_000_000, // all of them: the proxy cuts a request body at 10 MB (proxy.ts)
  qty: 100_000,
  giDocument: 50, // bpt.spbe.gi's document_number
  giPlate: 20,
};
const JPEG_URL = "data:image/jpeg;base64,";
const JPEG_MAGIC = Buffer.from("ffd8ff", "hex");
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;
const BASE64_BLOCK = 4;
const ISO_DATE = 10;
const KG = /^\d{1,6}(\.\d{1,3})?$/; // the cloud's bast_kg: a decimal string, at most 3 decimals
export const GI_TIMEOUT_MS = 10_000; // past this the gate goes on in manual mode (SOP-OPS-002 step 4)
const GI_CLAIM_S = 60; // a PENDING GI older than this is a crashed attempt and may be taken over
const GI_PRODUCTS = new Set(["LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"]);

const reason = cloudText(z.string().trim().min(LIMIT.reasonMin).max(LIMIT.reasonMax));
export const actorIn = loginIn; // the person acting now: its own code and PIN, whoever is signed in
export const decideIn = actorIn.extend({ action: z.enum(["allow", "reject"]), reason });
export const facilityIn = actorIn.extend({ ready: z.boolean() });
export const bastIn = actorIn
  .extend({
    number: cloudText(z.string().trim().min(1).max(LIMIT.number)),
    finished_at: z.iso.datetime({ offset: true }),
    kg: z.string().trim().regex(KG),
    // data:image/jpeg;base64,... each; none (or empty): the manual form
    photos_jpeg: z.array(z.string().max(LIMIT.photoChars)).max(LIMIT.photos).optional(),
    signers: cloudText(z.string().trim().min(1).max(LIMIT.signers)).optional(),
    reason: reason.optional(), // why no scan
  })
  .refine((b) => Number(b.kg) > 0 && Number(b.kg) <= LIMIT.kg, "INVALID_INPUT")
  .refine(
    (b) => (b.photos_jpeg ?? []).reduce((n, p) => n + p.length, 0) <= LIMIT.photosChars,
    "INVALID_INPUT",
  )
  .refine((b) => (b.photos_jpeg ?? []).length > 0 || (b.signers && b.reason), "INVALID_INPUT");
/** The roles a step asks the code and PIN of, each its own picker on the tablet. */
export const holdersIn = z.object({ role: z.enum([MANAGER, KEPALA_REGU, PETUGAS_ADMINISTRASI]) });
export const extraRolesIn = z.object({
  roles: z.array(z.enum(EXTRA_ROLES)).max(EXTRA_ROLES.length),
});

/** "CODE Nama", how the checklist and the logbook name who did a step. */
export const label = (s: { code: string; name: string }): string => `${s.code} ${s.name}`;

/** The staff typing its code and PIN now, if it holds one of `roles` (its own or an extra one; a Developer any), else 403 ROLE_NOT_ALLOWED with the allowed role codes (never staff data), so the tablet names who to call; the PIN check is sign-in's, with its limits, but a wrong PIN is 403: a 401 tells the tablet its own session ended and signs the gate keeper out (lib/call.ts). */
export async function actor(
  pool: Pool,
  input: z.infer<typeof actorIn>,
  roles: readonly string[],
  ip?: string,
): Promise<Staff> {
  const staff = await signIn(pool, { code: input.code, pin: input.pin }, ip).catch(
    (error: unknown) => {
      if (error instanceof Problem && error.status === HTTP.UNAUTHORIZED)
        throw new Problem(HTTP.FORBIDDEN, error.reason);
      throw error;
    },
  );
  const sql = "SELECT extra_roles FROM users WHERE id = $1";
  const extra = (await pool.query<{ extra_roles: string[] }>(sql, [staff.id])).rows[0];
  const held = [staff.role, ...(extra?.extra_roles ?? [])];
  if (staff.role !== DEVELOPER && !held.some((role) => roles.includes(role)))
    throw new Problem(HTTP.FORBIDDEN, "ROLE_NOT_ALLOWED", { roles: [...roles] });
  return staff;
}

/** Who may act as `role` (its own role or an extra one), in service, by code: name, code and role only, never a PIN hash; the picker that fills the code field. */
export async function holders(q: Queryable, role: string): Promise<Holder[]> {
  const sql = `SELECT code, name, $1::text AS role FROM users
    WHERE ${IN_SERVICE} AND (role = $1 OR $1 = ANY(extra_roles::text[])) ORDER BY code`;
  return (await q.query<Holder>(sql, [role])).rows;
}

/** The Manager's facility switch: unset is not ready, so a skid tank waits until the Manager says so. */
export async function facilityReady(q: Queryable): Promise<boolean> {
  const sql = "SELECT enabled FROM gate_settings WHERE key = 'facility_ready'";
  return (await q.query<{ enabled: boolean }>(sql)).rows[0]?.enabled ?? false;
}

export async function setFacility(pool: Pool, by: Staff, ready: boolean): Promise<boolean> {
  await inTx(pool, async (tx) => {
    const sql = `INSERT INTO gate_settings (key, enabled, updated_at, updated_by)
                 VALUES ('facility_ready', $1, now(), $2)
                 ON CONFLICT (key) DO UPDATE
                 SET enabled = EXCLUDED.enabled, updated_at = now(), updated_by = EXCLUDED.updated_by`;
    await tx.query(sql, [ready, by.id]);
    await audit(tx, by.id, "FACILITY_READY", { ready, by: label(by) });
  });
  return ready;
}

type Flow = "RECEIVING" | "DISPATCH";
type SopVisit = {
  flow: string;
  state: string;
  bast_recorded_at: string | null;
  verified_at: string | null;
  cylinders_out: number | null;
  gi_number: string | null;
  gi_state: string | null;
};

/** The visit, locked, still in site and of `flow`. */
async function open(tx: PoolClient, id: string, flow: Flow): Promise<SopVisit> {
  const sql = `SELECT flow, state, bast_recorded_at, verified_at, cylinders_out, gi_number, gi_state
    FROM visits WHERE id = $1 AND deleted_at IS NULL FOR UPDATE`;
  const [visit] = (await tx.query<SopVisit>(sql, [id])).rows;
  if (visit === undefined) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_VISIT");
  if (visit.state !== "IN_SITE") throw new Problem(HTTP.CONFLICT, "VISIT_CLOSED");
  if (visit.flow !== flow) throw new Problem(HTTP.CONFLICT, `NOT_${flow}`);
  return visit;
}

/** The tablet camera's JPEG: strict base64, a JPEG, not too large; 422 BAD_PHOTO otherwise. */
function jpeg(dataUrl: string): Buffer {
  const b64 = dataUrl.startsWith(JPEG_URL) ? dataUrl.slice(JPEG_URL.length) : "";
  const strict = BASE64.test(b64) && b64.length % BASE64_BLOCK === 0;
  const bytes = strict ? Buffer.from(b64, "base64") : Buffer.alloc(0);
  if (bytes.length > LIMIT.photoBytes || !bytes.subarray(0, JPEG_MAGIC.length).equals(JPEG_MAGIC))
    throw new Problem(HTTP.UNPROCESSABLE, "BAD_PHOTO");
  return bytes;
}

async function savePhoto(files: Files, bytes: Buffer): Promise<string> {
  const day = files.clock.now().toISOString().slice(0, ISO_DATE).replaceAll("-", "/");
  const ref = `bast/${day}/${newId()}.jpg`;
  const path = join(files.dataDir, ref);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, bytes);
  return ref;
}

/** A skid tank's BAST, by the Petugas Administrasi: its photos (one per page), or the manual form (signers and why no scan); once per visit. */
export async function recordBast(
  pool: Pool,
  id: string,
  input: z.infer<typeof bastIn> & { by: Staff },
  files: Files,
): Promise<void> {
  const { by } = input;
  const photos = (input.photos_jpeg ?? []).map(jpeg); // every one checked before anything is written
  await inTx(pool, async (tx) => {
    const visit = await open(tx, id, "RECEIVING");
    if (visit.bast_recorded_at !== null) throw new Problem(HTTP.CONFLICT, "ALREADY_RECORDED");
    const refs: string[] = [];
    for (const photo of photos) refs.push(await savePhoto(files, photo));
    const sql = `UPDATE visits SET bast_number = $2, bast_at = $3, bast_kg = $4, bast_signers = $5,
      bast_photos = $6, bast_manual = $7, bast_reason = $8, bast_by = $9, bast_by_name = $10,
      bast_recorded_at = now(), updated_at = now() WHERE id = $1`;
    const manual = photos.length === 0;
    await tx.query(sql, [
      id,
      input.number,
      input.finished_at,
      input.kg,
      input.signers ?? null,
      refs,
      manual,
      manual ? (input.reason ?? null) : null,
      by.id,
      label(by),
    ]);
  });
}

/** The Kepala Regu's verification of an agent truck's load, before the gate keeper counts; once. */
export async function verifyLoad(pool: Pool, id: string, by: Staff): Promise<void> {
  await inTx(pool, async (tx) => {
    const visit = await open(tx, id, "DISPATCH");
    if (visit.verified_at !== null) throw new Problem(HTTP.CONFLICT, "ALREADY_RECORDED");
    const sql = `UPDATE visits SET verified_by = $2, verified_by_name = $3, verified_at = now(),
      updated_at = now() WHERE id = $1`;
    await tx.query(sql, [id, by.id, label(by)]);
  });
}

type GiFacts = { qty: number; product: string | null; document: string | null; plate: string };

async function giFacts(q: Queryable, id: string): Promise<GiFacts> {
  const sql = `SELECT vi.cylinders_out AS qty, d.product, d.number AS document, ve.plate_display AS plate
    FROM visits vi JOIN vehicles ve ON ve.id = vi.vehicle_id
    LEFT JOIN documents d ON d.id = vi.document_id WHERE vi.id = $1`;
  const [row] = (await q.query<GiFacts>(sql, [id])).rows;
  if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "UNKNOWN_VISIT");
  return row;
}

export type GiDeps = { cloud: boolean; post?: (body: object) => Promise<GiAnswer> };

/** The cloud's GI number, or null: the switch is off, the product is not one the cloud posts, or no answer in 10 s; never an error. */
async function askCloud(deps: GiDeps, id: string, facts: GiFacts): Promise<string | null> {
  if (!deps.cloud || facts.product === null || !GI_PRODUCTS.has(facts.product)) return null;
  const body = {
    visit_id: id,
    product: facts.product,
    qty: facts.qty,
    ...(facts.document ? { document_number: facts.document.slice(0, LIMIT.giDocument) } : {}),
    plate: facts.plate.slice(0, LIMIT.giPlate),
  };
  const post = deps.post ?? ((b: object) => agenGi(b, GI_TIMEOUT_MS));
  return post(body).then(
    (answer) => answer.gi_number,
    () => null,
  );
}

/** An agent truck's Good Issue after the count: the cloud's number (gi_cloud on), else queued in manual mode under who pressed it; pressed again on a queued one, the cloud is asked again. */
export async function postGi(
  pool: Pool,
  id: string,
  by: Staff,
  deps: GiDeps,
): Promise<{ gi_number: string | null; state: "POSTED" | "QUEUED" }> {
  await inTx(pool, async (tx) => {
    const visit = await open(tx, id, "DISPATCH");
    if (visit.verified_at === null) throw new Problem(HTTP.CONFLICT, "VERIFY_FIRST");
    if (visit.cylinders_out === null) throw new Problem(HTTP.CONFLICT, "COUNT_FIRST");
    if (visit.gi_state === "POSTED") throw new Problem(HTTP.CONFLICT, "ALREADY_RECORDED");
    // The claim: a second tap waits on the lock, then finds PENDING; a claim older than a cloud call (a crash) is taken over.
    const claim = `UPDATE visits SET gi_state = 'PENDING', gi_at = now(), updated_at = now()
      WHERE id = $1 AND (gi_state IS DISTINCT FROM 'PENDING' OR gi_at < now() - make_interval(secs => $2))`;
    const taken = await tx.query(claim, [id, GI_CLAIM_S]);
    if (taken.rowCount !== 1) throw new Problem(HTTP.CONFLICT, "GI_IN_PROGRESS");
  });
  // Outside the lock (up to 10 s); visit_id is the cloud's idempotency key, so a taken-over claim gets the same number.
  const number = await askCloud(deps, id, await giFacts(pool, id));
  const state = number === null ? "QUEUED" : "POSTED";
  const sql = `UPDATE visits SET gi_number = $2, gi_state = $3, gi_by_name = $4, gi_at = now(),
    updated_at = now() WHERE id = $1 AND gi_state = 'PENDING'`;
  const done = await pool.query(sql, [id, number, state, label(by)]);
  if (done.rowCount !== 1) throw new Problem(HTTP.CONFLICT, "GI_IN_PROGRESS"); // a takeover finished first
  return { gi_number: number, state };
}

/** The staff's extra roles (SOP-OPS-002: one person may hold several); Developer only, audited. */
export async function setExtraRoles(
  pool: Pool,
  by: string,
  id: string,
  roles: readonly string[],
): Promise<void> {
  await inTx(pool, async (tx) => {
    const giver = (await tx.query<{ role: string }>("SELECT role FROM users WHERE id = $1", [by]))
      .rows[0];
    if (giver?.role !== DEVELOPER) throw new Problem(HTTP.FORBIDDEN, "ROLE_NOT_ALLOWED");
    const sql = `UPDATE users SET extra_roles = $2, updated_at = now()
      WHERE id = $1 AND deleted_at IS NULL RETURNING code`;
    const [row] = (await tx.query<{ code: string }>(sql, [id, [...new Set(roles)].sort()])).rows;
    if (row === undefined) throw new Problem(HTTP.NOT_FOUND, "STAFF_NOT_FOUND");
    await audit(tx, by, "STAFF_EXTRA_ROLES", { id, code: row.code, roles });
  });
}
