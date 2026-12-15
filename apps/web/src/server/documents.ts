import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";
import { z } from "zod";

import type { Document } from "../lib/api";
import { companyByCode } from "./companies";
import { inTx, type Queryable } from "./db";
import { HTTP, Problem } from "./http";
import type { NormalizePlate, Plate } from "./plates";
import { theSite } from "./site";
import { safeText } from "./text";

const NUMBER_MAX = 50;
const BULK = "LPG_BULK";

export const documentIn = z.object({
  type: z.enum(["SPA", "LO", "DO", "SPP", "BPPK"]),
  number: safeText(z.string().trim().min(1).max(NUMBER_MAX)),
  company_code: z.string().nullish(), // an SPA belongs to the company of its skid tank
  vehicle_plate: z.string().nullish(), // the skid tank of an SPA; optional for the others
  qty: z.number().positive(), // kg for bulk LPG, cylinders otherwise
  product: z.enum([BULK, "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"]),
  valid_from: z.iso.datetime({ offset: true }),
  valid_to: z.iso.datetime({ offset: true }),
});
export type DocumentIn = z.infer<typeof documentIn>;
type VehicleRow = { id: string; type: string; company_id: string };
type Owner = { companyId: string; vehicleId: string | null };

const LIST = `
  SELECT d.id, d.type, d.number, c.code AS company_code, c.name AS company_name,
         v.plate_display AS vehicle_plate, d.qty::float8 AS qty, d.uom, d.product,
         to_json(d.valid_from) #>> '{}' AS valid_from, to_json(d.valid_to) #>> '{}' AS valid_to,
         d.status
  FROM documents d JOIN companies c ON c.id = d.company_id LEFT JOIN vehicles v ON v.id = d.vehicle_id
  WHERE d.deleted_at IS NULL AND ($1::uuid[] IS NULL OR d.id = ANY($1))
  ORDER BY d.valid_from DESC, d.number`;
const INSERT = `INSERT INTO documents
  (id, type, number, site_id, company_id, vehicle_id, qty, uom, product, valid_from, valid_to, reason)
  VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'Dimasukkan di gate')`; // source GATE needs a reason: the form asks for one in a later task

export async function listDocuments(
  q: Queryable,
  ids: string[] | null = null,
): Promise<Document[]> {
  return (await q.query<Document>(LIST, [ids])).rows;
}

async function one(q: Queryable, id: string): Promise<Document> {
  const [doc] = await listDocuments(q, [id]);
  if (doc === undefined) throw new Problem(HTTP.NOT_FOUND, "DOCUMENT_NOT_FOUND");
  return doc;
}

/** A validity that ends after it starts; an SPA is for bulk LPG, an LO for cylinders. */
function checkTerms(input: DocumentIn): void {
  if (Date.parse(input.valid_to) <= Date.parse(input.valid_from))
    throw new Problem(HTTP.UNPROCESSABLE, "BAD_VALIDITY");
  const bulk = input.product === BULK;
  if ((input.type === "SPA" && !bulk) || (input.type === "LO" && bulk))
    throw new Problem(HTTP.UNPROCESSABLE, "PRODUCT_MISMATCH");
}

/** A vehicle in use (not deleted, not blocked) by its plate, as the gate finds it; 422 UNKNOWN_VEHICLE otherwise. */
async function usableVehicle(tx: PoolClient, key: string): Promise<VehicleRow> {
  const sql = `SELECT id, type, company_id FROM vehicles
    WHERE plate_key = $1 AND deleted_at IS NULL AND status = 'ACTIVE'`;
  const [vehicle] = (await tx.query<VehicleRow>(sql, [key])).rows;
  if (vehicle === undefined) throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_VEHICLE");
  return vehicle;
}

/** An SPA belongs to one skid tank, and so to its company. */
function spaOwner(vehicle: VehicleRow | null): Owner {
  if (vehicle?.type !== "SKID_TANK") throw new Problem(HTTP.UNPROCESSABLE, "SPA_NEEDS_SKID_TANK");
  return { companyId: vehicle.company_id, vehicleId: vehicle.id };
}

/** The others belong to a company (an LO to an agent), for one of its vehicles or any. */
async function companyOwner(
  tx: PoolClient,
  input: DocumentIn,
  vehicle: VehicleRow | null,
): Promise<Owner> {
  const company = input.company_code ? await companyByCode(tx, input.company_code) : null;
  if (company === null) throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_COMPANY");
  if (input.type === "LO" && company.kind !== "AGENT")
    throw new Problem(HTTP.UNPROCESSABLE, "LO_NEEDS_AGENT");
  if (vehicle && vehicle.company_id !== company.id)
    throw new Problem(HTTP.UNPROCESSABLE, "VEHICLE_COMPANY_MISMATCH");
  return { companyId: company.id, vehicleId: vehicle?.id ?? null };
}

async function refuseTaken(tx: PoolClient, type: string, number: string): Promise<void> {
  const sql = "SELECT 1 FROM documents WHERE type = $1 AND number = $2";
  if ((await tx.query(sql, [type, number])).rowCount)
    throw new Problem(HTTP.CONFLICT, "DOCUMENT_TAKEN");
}

/** An SPA/LO (or DO/SPP/BPPK) entered here, edge-local until documents come from central and the ERP; checked the way the gate matches them. */
export async function createDocument(
  pool: Pool,
  input: DocumentIn,
  plates: NormalizePlate,
): Promise<Document> {
  checkTerms(input);
  const plate: Plate | null = input.vehicle_plate ? await plates(input.vehicle_plate) : null;
  if (input.vehicle_plate && plate === null)
    throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_VEHICLE");
  const number = input.number.toUpperCase(); // as printed on the document
  const id = await inTx(pool, async (tx) => {
    const vehicle = plate ? await usableVehicle(tx, plate.key) : null;
    const owner = input.type === "SPA" ? spaOwner(vehicle) : await companyOwner(tx, input, vehicle);
    await refuseTaken(tx, input.type, number);
    const site = await theSite(tx);
    const docId = newId();
    const uom = input.product === BULK ? "KG" : "CYL";
    const terms = [input.qty, uom, input.product, input.valid_from, input.valid_to];
    await tx.query(INSERT, [
      docId,
      input.type,
      number,
      site.id,
      owner.companyId,
      owner.vehicleId,
      ...terms,
    ]);
    return docId;
  });
  return one(pool, id);
}

/** An OPEN document taken back (entered wrong, order cancelled): the gate no longer accepts it; one already used stays as it is. */
export async function cancelDocument(pool: Pool, id: string): Promise<Document> {
  await inTx(pool, async (tx) => {
    const sql = "SELECT status FROM documents WHERE id = $1 AND deleted_at IS NULL FOR UPDATE";
    const [doc] = (await tx.query<{ status: string }>(sql, [id])).rows;
    if (doc === undefined) throw new Problem(HTTP.NOT_FOUND, "DOCUMENT_NOT_FOUND");
    if (doc.status !== "OPEN") throw new Problem(HTTP.CONFLICT, "DOCUMENT_NOT_OPEN");
    const cancel = "UPDATE documents SET status = 'CANCELLED', updated_at = now() WHERE id = $1";
    await tx.query(cancel, [id]);
  });
  return one(pool, id);
}
