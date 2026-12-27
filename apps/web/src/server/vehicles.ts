import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Vehicle } from "../lib/api";
import { MAX_TAGS, TAG_SIDES, type TagSide, type TagUpload } from "../lib/rfid";
import type { DaftarTag, TagBody } from "./agen";
import { companyByCode } from "./companies";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import type { NormalizePlate } from "./plates";
import { audit } from "./roles";

const COMPANY_KIND = { SKID_TANK: "TRANSPORTER", AGENT_TRUCK: "AGENT", OWNER: null } as const; // OWNER (Truk BPT): any company's
// hex; a Gen2 tag holds a 96-bit EPC, 24 characters, as a rule
const EPC = /^[0-9A-F]{8,64}$/;
const CAPACITY_MAX = 100_000; // kg or cylinders, far above any skid tank or truck

const CAPACITY = z.number().positive().max(CAPACITY_MAX); // kg (skid tank) or cylinders (truck)

// its RFID tag comes after, through setTag: the cloud registers every tag first
export const vehicleIn = z.object({
  plate: z.string(),
  type: z.enum(["SKID_TANK", "AGENT_TRUCK", "OWNER"]),
  company_code: z.string(),
  capacity: CAPACITY.nullish(),
});
export const tagIn = z.object({ epc: z.string() });
// Pasang tag names the truck's side; Tag hilang (tagIn) needs only the epc
export const tagSetIn = tagIn.extend({ side: z.enum(TAG_SIDES) });
export const detailsIn = z.object({
  status: z.enum(["ACTIVE", "BLOCKED"]),
  kir_valid_until: z.iso.date().nullable(), // the KIR's last valid day, WIB
  capacity: CAPACITY.nullable(),
});
type VehicleIn = z.infer<typeof vehicleIn>;
type DetailsIn = z.infer<typeof detailsIn>;
type TagRow = { id: string; vehicle_id: string; status: string; deleted_at: Date | null };
/** agenDaftarTag, bound to who registers; tests pass a fake cloud. */
export type RegisterTag = (body: TagBody) => Promise<DaftarTag>;

const CLOUD_REFUSED = {
  "tag-dipakai": [HTTP.CONFLICT, "TAG_CLOUD_TAKEN"],
  "tag-ada": [HTTP.CONFLICT, "TAG_CLOUD_HAS_TAG"],
  "sisi-dipakai": [HTTP.CONFLICT, "TAG_CLOUD_SIDE_TAKEN"],
  "kendaraan-tidak-ada": [HTTP.CONFLICT, "TAG_CLOUD_NO_VEHICLE"],
  batas: [HTTP.TOO_MANY, "TAG_CLOUD_LIMIT"],
} as const;

const LIST = `
  SELECT v.id, v.plate_display AS plate, v.plate_key, v.type, c.code AS company_code,
         c.name AS company_name, v.status, v.kir_valid_until::text AS kir_valid_until,
         COALESCE(v.capacity_kg, v.capacity_cylinders)::float8 AS capacity,
         to_json(v.created_at) #>> '{}' AS created_at,
         COALESCE((SELECT json_agg(json_build_object('epc', t.epc, 'status', t.status, 'side', t.side)
                                   ORDER BY t.status, t.issued_at DESC NULLS LAST)
                   FROM rfid_tags t WHERE t.vehicle_id = v.id AND t.deleted_at IS NULL), '[]') AS tags
  FROM vehicles v JOIN companies c ON c.id = v.company_id
  WHERE v.deleted_at IS NULL AND ($1::uuid[] IS NULL OR v.id = ANY($1))
  ORDER BY v.plate_key`;
const REVOKE_ALL = `UPDATE rfid_tags SET status = 'REVOKED', updated_at = now()
  WHERE vehicle_id = $1 AND status = 'ACTIVE'`;
// how many other ACTIVE tags the vehicle has, and whether one of them is on this side
const OTHER_ACTIVE = `SELECT count(*)::int AS n, bool_or(side = $3) AS side_taken FROM rfid_tags
  WHERE vehicle_id = $1 AND status = 'ACTIVE' AND deleted_at IS NULL AND epc <> $2`;
const TAKE_OVER = `UPDATE rfid_tags SET vehicle_id = $2, status = 'ACTIVE', deleted_at = NULL,
  side = $3, issued_at = now(), updated_at = now() WHERE id = $1`;
// the cloud's id too when it made one, so its master pull updates this row instead of taking it over
const CONFIRM = `UPDATE rfid_tags SET id = COALESCE($2::uuid, id), cloud_confirmed_at = now(),
  updated_at = now() WHERE epc = $1`;

/** A tag as a reader or its label prints it; the gate reads tags with the same rule (edge lanes._epc). */
export function epcOf(raw: string): string {
  const epc = raw.replace(/[\s:-]/g, "").toUpperCase();
  if (!EPC.test(epc)) throw new Problem(HTTP.UNPROCESSABLE, "BAD_EPC");
  return epc;
}

/** The vehicles in use, by plate, each with its tags (the ACTIVE ones first). */
export async function listVehicles(q: Queryable, ids: string[] | null = null): Promise<Vehicle[]> {
  return (await q.query<Vehicle>(LIST, [ids])).rows;
}

async function one(q: Queryable, id: string): Promise<Vehicle> {
  const [vehicle] = await listVehicles(q, [id]);
  if (vehicle === undefined) throw new Problem(HTTP.NOT_FOUND, "VEHICLE_NOT_FOUND");
  return vehicle;
}

/** The vehicle in use, locked for the transaction: its type, or 404 VEHICLE_NOT_FOUND. */
async function lock(tx: PoolClient, id: string): Promise<VehicleIn["type"]> {
  const sql = "SELECT type FROM vehicles WHERE id = $1 AND deleted_at IS NULL FOR UPDATE";
  const [found] = (await tx.query<{ type: VehicleIn["type"] }>(sql, [id])).rows;
  if (found === undefined) throw new Problem(HTTP.NOT_FOUND, "VEHICLE_NOT_FOUND");
  return found.type;
}

function inUse(tag: TagRow): boolean {
  return tag.status === "ACTIVE" && tag.deleted_at === null;
}

/** 409 EPC_TAKEN while the tag still opens the gate for another vehicle in use. */
async function refuseTaken(q: Queryable, ownerId: string): Promise<void> {
  const sql = "SELECT plate_display AS plate FROM vehicles WHERE id = $1 AND deleted_at IS NULL";
  const [owner] = (await q.query<{ plate: string }>(sql, [ownerId])).rows;
  if (owner) throw new Problem(HTTP.CONFLICT, "EPC_TAKEN", { plate: owner.plate });
}

/** The row holding epc, if any; 409 EPC_TAKEN while it opens the gate for another vehicle. */
async function freeTag(
  q: Queryable,
  vehicleId: string,
  epc: string,
  lockIt: boolean,
): Promise<TagRow | undefined> {
  const sql = "SELECT id, vehicle_id, status, deleted_at FROM rfid_tags WHERE epc = $1";
  const [tag] = (await q.query<TagRow>(lockIt ? `${sql} FOR UPDATE` : sql, [epc])).rows;
  if (tag && tag.vehicle_id !== vehicleId && inUse(tag)) await refuseTaken(q, tag.vehicle_id);
  return tag;
}

/** 409 TAG_LIMIT when the vehicle already has MAX_TAGS other ACTIVE tags (one must be marked lost first), TAG_SIDE_TAKEN when one is on this side. */
async function refuseFull(
  q: Queryable,
  vehicleId: string,
  epc: string,
  side: TagSide,
): Promise<void> {
  type Row = { n: number; side_taken: boolean | null };
  const [row] = (await q.query<Row>(OTHER_ACTIVE, [vehicleId, epc, side])).rows;
  if ((row?.n ?? 0) >= MAX_TAGS) throw new Problem(HTTP.CONFLICT, "TAG_LIMIT");
  if (row?.side_taken) throw new Problem(HTTP.CONFLICT, "TAG_SIDE_TAKEN");
}

type NewTag = { epc: string; side: TagSide; cloudId: string | null };

/** The tag, accepted by the cloud (its id when new), becomes one of the vehicle's ACTIVE tags on its side, its others kept; a row used before is taken over, as epc is unique. */
async function attach(tx: PoolClient, vehicleId: string, t: NewTag): Promise<void> {
  const tag = await freeTag(tx, vehicleId, t.epc, true);
  await refuseFull(tx, vehicleId, t.epc, t.side);
  if (tag === undefined) {
    const insert = `INSERT INTO rfid_tags (id, epc, vehicle_id, status, side, issued_at)
      VALUES ($1, $2, $3, 'ACTIVE', $4, now())`;
    await tx.query(insert, [t.cloudId ?? newId(), t.epc, vehicleId, t.side]);
  } else if (tag.vehicle_id !== vehicleId || !inUse(tag)) {
    await tx.query(TAKE_OVER, [tag.id, vehicleId, t.side]);
  }
  await tx.query(CONFIRM, [t.epc, t.cloudId]);
}

/** The cloud's id for a new tag (null: it had it already); its refusal, or no cloud, as a Problem. */
function accepted(answer: DaftarTag): string | null {
  if (!answer.online) throw new Problem(HTTP.UNAVAILABLE, "TAG_CLOUD_OFFLINE");
  if (answer.hasil === "tolak") {
    const [status, reason] = CLOUD_REFUSED[answer.alasan];
    throw new Problem(status, reason);
  }
  return answer.hasil === "baru" ? answer.id : null;
}

/** [capacity_kg, capacity_cylinders]: a skid tank's in kg, a truck's in whole cylinders (else 422 INVALID_INPUT). */
function capacityColumns(
  type: VehicleIn["type"],
  capacity: number | null,
): [number | null, number | null] {
  if (type === "SKID_TANK") return [capacity, null];
  if (capacity !== null && !Number.isInteger(capacity))
    throw new Problem(HTTP.UNPROCESSABLE, "INVALID_INPUT");
  return [null, capacity];
}

type Registration = { display: string; key: string; type: VehicleIn["type"]; companyId: string };

/** The vehicle with this plate: a new one, or one deleted before and registered again (the same plate is the same vehicle); 409 PLATE_TAKEN while it is in use. */
async function register(tx: PoolClient, v: Registration): Promise<string> {
  const sql = "SELECT id, deleted_at FROM vehicles WHERE plate_key = $1 FOR UPDATE";
  const [found] = (await tx.query<{ id: string; deleted_at: Date | null }>(sql, [v.key])).rows;
  if (found === undefined) {
    const id = newId();
    const insert = `INSERT INTO vehicles (id, plate_display, plate_key, type, company_id)
      VALUES ($1, $2, $3, $4, $5)`;
    await tx.query(insert, [id, v.display, v.key, v.type, v.companyId]);
    return id;
  }
  if (found.deleted_at === null) throw new Problem(HTTP.CONFLICT, "PLATE_TAKEN");
  const again = `UPDATE vehicles SET plate_display = $2, type = $3, company_id = $4, status = 'ACTIVE',
    deleted_at = NULL, updated_at = now() WHERE id = $1`;
  await tx.query(again, [found.id, v.display, v.type, v.companyId]);
  return found.id;
}

export async function createVehicle(
  pool: Pool,
  input: VehicleIn,
  plates: NormalizePlate,
  by?: string,
): Promise<Vehicle> {
  const plate = await plates(input.plate);
  if (plate === null) throw new Problem(HTTP.UNPROCESSABLE, "BAD_PLATE");
  const id = await inTx(pool, async (tx) => {
    const company = await companyByCode(tx, input.company_code);
    const kind = COMPANY_KIND[input.type];
    if (company === null || (kind !== null && company.kind !== kind))
      throw new Problem(HTTP.UNPROCESSABLE, "COMPANY_TYPE_MISMATCH");
    const vehicleId = await register(tx, { ...plate, type: input.type, companyId: company.id });
    if (input.capacity != null) {
      const [kg, cylinders] = capacityColumns(input.type, input.capacity);
      const sql = "UPDATE vehicles SET capacity_kg = $2, capacity_cylinders = $3 WHERE id = $1";
      await tx.query(sql, [vehicleId, kg, cylinders]);
    }
    // a Truk BPT passes on RFID and plate alone, so who registered it must be on record
    if (by) await audit(tx, by, "VEHICLE_CREATED", { plate: plate.display, type: input.type });
    return vehicleId;
  });
  return one(pool, id);
}

/** An RFID tag on one side of the vehicle, beside its other active one if any (at most MAX_TAGS, else 409 TAG_LIMIT; one per side, else 409 TAG_SIDE_TAKEN). The cloud registers it first: offline or refused, nothing changes here. */
export async function setTag(
  pool: Pool,
  id: string,
  input: z.infer<typeof tagSetIn>,
  cloud: RegisterTag,
): Promise<Vehicle> {
  const epc = epcOf(input.epc);
  await one(pool, id);
  await freeTag(pool, id, epc, false); // a local clash is refused before the cloud hears of it
  await refuseFull(pool, id, epc, input.side);
  const cloudId = accepted(await cloud({ vehicle_id: id, epc, sisi: input.side }));
  await inTx(pool, async (tx) => {
    await lock(tx, id);
    await attach(tx, id, { epc, side: input.side, cloudId });
  });
  return one(pool, id);
}

const UNCONFIRMED = `
  SELECT t.id, t.epc, t.vehicle_id, v.plate_display AS plate FROM rfid_tags t
  JOIN vehicles v ON v.id = t.vehicle_id
  WHERE t.status = 'ACTIVE' AND t.deleted_at IS NULL AND v.deleted_at IS NULL
    AND t.cloud_confirmed_at IS NULL
  ORDER BY t.issued_at NULLS LAST, t.epc`;
// past these the next tags would fail the same way: stop and report
const STOP = new Set(["TAG_CLOUD_LIMIT", "TAG_CLOUD_OFFLINE", "AGEN_DOWN"]);

/** One-time: the active tags made here before the cloud registered tags go to it one by one; each answer per tag, stopping at the daily limit or when the cloud or the agent is gone. */
export async function uploadTags(pool: Pool, cloud: RegisterTag): Promise<TagUpload[]> {
  type Row = { id: string; epc: string; vehicle_id: string; plate: string };
  const out: TagUpload[] = [];
  for (const t of (await pool.query<Row>(UNCONFIRMED)).rows) {
    try {
      // one at a time on purpose: the cloud counts each against the PC's daily limit
      const cloudId = accepted(await cloud({ vehicle_id: t.vehicle_id, epc: t.epc }));
      await pool.query(`${CONFIRM} AND id = $3`, [t.epc, cloudId, t.id]);
      out.push({ epc: t.epc, plate: t.plate, outcome: cloudId ? "baru" : "sudah" });
    } catch (error) {
      if (!(error instanceof Problem)) throw error;
      out.push({ epc: t.epc, plate: t.plate, outcome: error.reason });
      if (STOP.has(error.reason)) break;
    }
  }
  return out;
}

/** What the gate checks besides the plate and the tag: BLOCKED is held, so is a KIR past its day. */
export async function setDetails(pool: Pool, id: string, input: DetailsIn): Promise<Vehicle> {
  await inTx(pool, async (tx) => {
    const [kg, cylinders] = capacityColumns(await lock(tx, id), input.capacity);
    const sql = `UPDATE vehicles SET status = $2, kir_valid_until = $3, capacity_kg = $4,
      capacity_cylinders = $5, updated_at = now() WHERE id = $1`;
    await tx.query(sql, [id, input.status, input.kir_valid_until, kg, cylinders]);
  });
  return one(pool, id);
}

/** One ACTIVE tag (by epc) is lost: the gate stops knowing it (only ACTIVE tags open it), the other stays; setTag gives a new one. */
export async function loseTag(pool: Pool, id: string, raw: string): Promise<Vehicle> {
  const epc = epcOf(raw);
  await inTx(pool, async (tx) => {
    await lock(tx, id);
    const sql = `UPDATE rfid_tags SET status = 'LOST', updated_at = now()
      WHERE vehicle_id = $1 AND epc = $2 AND status = 'ACTIVE' AND deleted_at IS NULL`;
    if ((await tx.query(sql, [id, epc])).rowCount === 0)
      throw new Problem(HTTP.CONFLICT, "NO_ACTIVE_TAG");
  });
  return one(pool, id);
}

/** Soft delete: visits keep their vehicle; its tags are revoked, and the plate and the tag can be registered again. */
export async function deleteVehicle(pool: Pool, id: string): Promise<void> {
  await inTx(pool, async (tx) => {
    await lock(tx, id);
    await tx.query("UPDATE vehicles SET deleted_at = now(), updated_at = now() WHERE id = $1", [
      id,
    ]);
    await tx.query(REVOKE_ALL, [id]);
  });
}
