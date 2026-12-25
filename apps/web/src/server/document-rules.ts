import "server-only";

import type { PoolClient } from "pg";

import { localDate, localTime } from "../lib/days";
import { isClearReason } from "../lib/reason-min";
import type { CekDokumen } from "./agen";
import { companyByCode } from "./companies";
import type { Queryable } from "./db";
import { HTTP, Problem } from "./http";
import type { NormalizePlate, Plate } from "./plates";

const YEAR_MIN = 2001;
const YEAR_MAX = 2099;
const YEAR_DIGITS = 4; // YYYY of YYYY-MM-DD
export const BULK = "LPG_BULK";

export type CloudCheck = (type: string, number: string) => Promise<CekDokumen>;

/** Who makes or changes a document at the gate, and how plates are read; `check` asks the cloud (createDocument only). */
export type GateHand = { staff: string; plates: NormalizePlate; check?: CloudCheck };

export type VehicleRow = { id: string; type: string; company_id: string };
type Owner = { companyId: string; vehicleId: string | null };
type Terms = { type: string; product: string; valid_from: string; valid_to: string };
export type Stored = {
  id: string;
  type: string;
  status: string;
  source: string;
  product: string;
  company_id: string;
  company_code: string;
  company_name: string;
  vehicle_id: string | null;
  vehicle_plate: string | null;
  qty: number;
  valid_from: string;
  valid_to: string;
};

const STORED = `
  SELECT d.id, d.type, d.status, d.source, d.product, d.company_id, c.code AS company_code,
         c.name AS company_name, d.vehicle_id, v.plate_display AS vehicle_plate, d.qty::float8 AS qty,
         to_json(d.valid_from) #>> '{}' AS valid_from, to_json(d.valid_to) #>> '{}' AS valid_to
  FROM documents d JOIN companies c ON c.id = d.company_id LEFT JOIN vehicles v ON v.id = d.vehicle_id
  WHERE d.id = $1 AND d.deleted_at IS NULL FOR UPDATE OF d`;

/** A clear reason, as the cloud's alasan_jelas and ck_documents_gate_reason (lib/reason-min). */
export function clearReason(text: string | undefined): string {
  const r = (text ?? "").trim();
  if (r === "") throw new Problem(HTTP.BAD_REQUEST, "REASON_REQUIRED");
  if (!isClearReason(r)) throw new Problem(HTTP.UNPROCESSABLE, "REASON_UNCLEAR");
  return r;
}

/** The year of `iso` on the site's clock, as the cloud judges it. */
function year(iso: string, timeZone: string): number {
  return Number(localDate(new Date(iso), timeZone).slice(0, YEAR_DIGITS));
}

/** A validity inside 2001..2099 (site time) that does not end before it starts; an SPA and a skid tank's LO are for bulk LPG, an agent's LO for cylinders. */
export function checkTerms(input: Terms, timeZone: string, skidTank: boolean): void {
  const years = [year(input.valid_from, timeZone), year(input.valid_to, timeZone)];
  if (
    Date.parse(input.valid_to) < Date.parse(input.valid_from) ||
    years.some((y) => y < YEAR_MIN || y > YEAR_MAX)
  )
    throw new Problem(HTTP.UNPROCESSABLE, "BAD_VALIDITY");
  const bulk = input.product === BULK;
  if ((input.type === "SPA" && !bulk) || (input.type === "LO" && bulk !== skidTank))
    throw new Problem(HTTP.UNPROCESSABLE, "PRODUCT_MISMATCH");
}

/** A vehicle in use (not deleted, not blocked) by its plate, as the gate finds it; 422 UNKNOWN_VEHICLE otherwise. */
export async function usableVehicle(
  q: Queryable,
  plates: NormalizePlate,
  text: string | null | undefined,
): Promise<VehicleRow | null> {
  if (!text) return null;
  const plate: Plate | null = await plates(text);
  if (plate === null) throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_VEHICLE");
  const sql = `SELECT id, type, company_id FROM vehicles
    WHERE plate_key = $1 AND deleted_at IS NULL AND status = 'ACTIVE'`;
  const [vehicle] = (await q.query<VehicleRow>(sql, [plate.key])).rows;
  if (vehicle === undefined) throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_VEHICLE");
  return vehicle;
}

/** A skid tank's document, its SPA or its own LO: bulk LPG for that one vehicle, and so for its company (Abel 2026-12-25). */
function skidTankOwner(vehicle: VehicleRow | null): Owner {
  if (vehicle?.type !== "SKID_TANK") throw new Problem(HTTP.UNPROCESSABLE, "SPA_NEEDS_SKID_TANK");
  return { companyId: vehicle.company_id, vehicleId: vehicle.id };
}

/** A company's document, for one of its vehicles or any; an LO is an agent's. */
async function companyOwner(
  q: Queryable,
  type: string,
  companyCode: string | null | undefined,
  vehicle: VehicleRow | null,
): Promise<Owner> {
  const company = companyCode ? await companyByCode(q, companyCode) : null;
  if (company === null) throw new Problem(HTTP.UNPROCESSABLE, "UNKNOWN_COMPANY");
  if (type === "LO" && company.kind !== "AGENT")
    throw new Problem(HTTP.UNPROCESSABLE, "LO_NEEDS_AGENT");
  if (vehicle && vehicle.company_id !== company.id)
    throw new Problem(HTTP.UNPROCESSABLE, "VEHICLE_COMPANY_MISMATCH");
  return { companyId: company.id, vehicleId: vehicle?.id ?? null };
}

/** An SPA, and an LO naming a skid tank, that skid tank's; the others a company's. */
export async function ownerOf(
  q: Queryable,
  type: string,
  companyCode: string | null | undefined,
  vehicle: VehicleRow | null,
): Promise<Owner> {
  if (type === "SPA" || (type === "LO" && vehicle?.type === "SKID_TANK"))
    return skidTankOwner(vehicle);
  return companyOwner(q, type, companyCode, vehicle);
}

export async function staffName(q: Queryable, staff: string): Promise<string> {
  const sql = "SELECT name FROM users WHERE id = $1";
  const [user] = (await q.query<{ name: string }>(sql, [staff])).rows;
  if (user === undefined) throw new Problem(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
  return user.name;
}

/** The document as stored, locked for the change; 404 when there is none. */
export async function stored(tx: PoolClient, id: string): Promise<Stored> {
  const [doc] = (await tx.query<Stored>(STORED, [id])).rows;
  if (doc === undefined) throw new Problem(HTTP.NOT_FOUND, "DOCUMENT_NOT_FOUND");
  return doc;
}

/** Only an OPEN document changes; the others with the reason the cloud gives (Decision 12). */
export async function refuseNotOpen(tx: PoolClient, doc: Stored): Promise<void> {
  if (doc.status === "OPEN") return;
  if (doc.status === "IN_USE") throw inUse(await truckInside(tx, doc.id));
  throw new Problem(
    HTTP.CONFLICT,
    doc.status === "CONSUMED" ? "DOCUMENT_CONSUMED" : "DOCUMENT_CANCELLED",
  );
}

type Inside = { plate: string; since: string };

/** The truck inside on this document; null when none is (its visit was cancelled at the gate). */
async function truckInside(tx: PoolClient, id: string): Promise<Inside | null> {
  const sql = `SELECT v.plate_display AS plate, s.timezone, vi.gate_in_at
      FROM visits vi JOIN vehicles v ON v.id = vi.vehicle_id JOIN sites s ON s.id = vi.site_id
      WHERE vi.document_id = $1 AND vi.state = 'IN_SITE' AND vi.deleted_at IS NULL
      ORDER BY vi.gate_in_at DESC LIMIT 1`;
  type Row = { plate: string; timezone: string; gate_in_at: Date };
  const [visit] = (await tx.query<Row>(sql, [id])).rows;
  return visit ? { plate: visit.plate, since: localTime(visit.gate_in_at, visit.timezone) } : null;
}

const inUse = (truck: Inside | null) => new Problem(HTTP.CONFLICT, "DOCUMENT_IN_USE", truck ?? {});

/** A document goes away in any status but while a truck is inside on it. */
export async function refuseTruckInside(tx: PoolClient, id: string): Promise<void> {
  const truck = await truckInside(tx, id);
  if (truck) throw inUse(truck);
}
