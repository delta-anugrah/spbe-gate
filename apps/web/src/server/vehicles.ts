import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Vehicle } from "../lib/api";
import { companyByCode } from "./companies";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import type { NormalizePlate } from "./plates";

const COMPANY_KIND = { SKID_TANK: "TRANSPORTER", AGENT_TRUCK: "AGENT" } as const;
// hex; a Gen2 tag holds a 96-bit EPC, 24 characters, as a rule
const EPC = /^[0-9A-F]{8,64}$/;
const CAPACITY_MAX = 100_000; // kg or cylinders, far above any skid tank or truck

const CAPACITY = z.number().positive().max(CAPACITY_MAX); // kg (skid tank) or cylinders (truck)

export const vehicleIn = z.object({
  plate: z.string(),
  type: z.enum(["SKID_TANK", "AGENT_TRUCK"]),
  company_code: z.string(),
  epc: z.string().nullish(), // its RFID tag; can also be set later
  capacity: CAPACITY.nullish(),
});
export const tagIn = z.object({ epc: z.string() });
export const detailsIn = z.object({
  status: z.enum(["ACTIVE", "BLOCKED"]),
  kir_valid_until: z.iso.date().nullable(), // the KIR's last valid day, WIB
  capacity: CAPACITY.nullable(),
});
type VehicleIn = z.infer<typeof vehicleIn>;
type DetailsIn = z.infer<typeof detailsIn>;
type TagRow = { id: string; vehicle_id: string; status: string; deleted_at: Date | null };

const LIST = `
  SELECT v.id, v.plate_display AS plate, v.plate_key, v.type, c.code AS company_code,
         c.name AS company_name, v.status, v.kir_valid_until::text AS kir_valid_until,
         COALESCE(v.capacity_kg, v.capacity_cylinders)::float8 AS capacity,
         COALESCE((SELECT json_agg(json_build_object('epc', t.epc, 'status', t.status)
                                   ORDER BY t.status, t.issued_at DESC NULLS LAST)
                   FROM rfid_tags t WHERE t.vehicle_id = v.id AND t.deleted_at IS NULL), '[]') AS tags
  FROM vehicles v JOIN companies c ON c.id = v.company_id
  WHERE v.deleted_at IS NULL AND ($1::uuid[] IS NULL OR v.id = ANY($1))
  ORDER BY v.plate_key`;
const REVOKE_OTHERS = `UPDATE rfid_tags SET status = 'REVOKED', updated_at = now()
  WHERE vehicle_id = $1 AND status = 'ACTIVE' AND epc <> $2`;
const TAKE_OVER = `UPDATE rfid_tags SET vehicle_id = $2, status = 'ACTIVE', deleted_at = NULL,
  issued_at = now(), updated_at = now() WHERE id = $1`;

/** A tag as a reader or its label prints it; the gate reads tags with the same rule (edge lanes._epc). */
export function epcOf(raw: string): string {
  const epc = raw.replace(/[\s:-]/g, "").toUpperCase();
  if (!EPC.test(epc)) throw new Problem(HTTP.UNPROCESSABLE, "BAD_EPC");
  return epc;
}

/** The vehicles in use, by plate, each with its tags (the ACTIVE one first). */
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
async function refuseTaken(tx: PoolClient, ownerId: string): Promise<void> {
  const sql = "SELECT plate_display AS plate FROM vehicles WHERE id = $1 AND deleted_at IS NULL";
  const [owner] = (await tx.query<{ plate: string }>(sql, [ownerId])).rows;
  if (owner) throw new Problem(HTTP.CONFLICT, "EPC_TAKEN", { plate: owner.plate });
}

/** epc becomes the vehicle's one ACTIVE tag, its others revoked; a row used before (revoked, lost, a deleted vehicle's) is taken over, as epc is unique. */
async function attach(tx: PoolClient, vehicleId: string, epc: string): Promise<void> {
  const sql = "SELECT id, vehicle_id, status, deleted_at FROM rfid_tags WHERE epc = $1 FOR UPDATE";
  const [tag] = (await tx.query<TagRow>(sql, [epc])).rows;
  if (tag && tag.vehicle_id !== vehicleId && inUse(tag)) await refuseTaken(tx, tag.vehicle_id);
  await tx.query(REVOKE_OTHERS, [vehicleId, epc]);
  if (tag === undefined) {
    const insert = `INSERT INTO rfid_tags (id, epc, vehicle_id, status, issued_at)
      VALUES ($1, $2, $3, 'ACTIVE', now())`;
    await tx.query(insert, [newId(), epc, vehicleId]);
  } else if (tag.vehicle_id !== vehicleId || !inUse(tag)) {
    await tx.query(TAKE_OVER, [tag.id, vehicleId]);
  }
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
): Promise<Vehicle> {
  const plate = await plates(input.plate);
  if (plate === null) throw new Problem(HTTP.UNPROCESSABLE, "BAD_PLATE");
  const epc = input.epc ? epcOf(input.epc) : null;
  const id = await inTx(pool, async (tx) => {
    const company = await companyByCode(tx, input.company_code);
    if (company === null || company.kind !== COMPANY_KIND[input.type])
      throw new Problem(HTTP.UNPROCESSABLE, "COMPANY_TYPE_MISMATCH");
    const vehicleId = await register(tx, { ...plate, type: input.type, companyId: company.id });
    if (input.capacity != null) {
      const [kg, cylinders] = capacityColumns(input.type, input.capacity);
      const sql = "UPDATE vehicles SET capacity_kg = $2, capacity_cylinders = $3 WHERE id = $1";
      await tx.query(sql, [vehicleId, kg, cylinders]);
    }
    if (epc !== null) await attach(tx, vehicleId, epc);
    return vehicleId;
  });
  return one(pool, id);
}

/** The vehicle's RFID tag: a first one, or a new one for a lost tag; the old tag no longer opens the gate. */
export async function setTag(pool: Pool, id: string, raw: string): Promise<Vehicle> {
  const epc = epcOf(raw);
  await inTx(pool, async (tx) => {
    await lock(tx, id);
    await attach(tx, id, epc);
  });
  return one(pool, id);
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

/** Its ACTIVE tag is lost: the gate stops knowing it (only ACTIVE tags open it); setTag gives a new one. */
export async function loseTag(pool: Pool, id: string): Promise<Vehicle> {
  await inTx(pool, async (tx) => {
    await lock(tx, id);
    const sql = `UPDATE rfid_tags SET status = 'LOST', updated_at = now()
      WHERE vehicle_id = $1 AND status = 'ACTIVE' AND deleted_at IS NULL`;
    if ((await tx.query(sql, [id])).rowCount === 0)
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
    await tx.query(REVOKE_OTHERS, [id, ""]);
  });
}
