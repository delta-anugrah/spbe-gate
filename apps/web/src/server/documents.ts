import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool } from "pg";
import { z } from "zod";

import type { Document } from "../lib/api";
import { localTime } from "../lib/days";
import { cekDokumen } from "./agen";
import { inTx, type Queryable } from "./db";
import {
  BULK,
  checkTerms,
  clearReason,
  type GateHand,
  ownerOf,
  refuseNotOpen,
  staffName,
  stored,
  usableVehicle,
} from "./document-rules";
import { HTTP, Problem } from "./http";
import { audit } from "./roles";
import { theSite } from "./site";
import { safeText } from "./text";

export type { CloudCheck, GateHand } from "./document-rules";

const NUMBER_MAX = 50;
const REASON_MAX = 500;
const QTY_MAX = 99_999_999_999.999; // numeric(14,3), as the cloud keeps it
const QTY_SCALE = 1000;
const ROUNDING = 1e-6; // what float arithmetic leaves of a value with 3 decimals
const UNIQUE_VIOLATION = "23505";
const CONTROL = /\p{Cc}/u; // the cloud refuses control characters in any text (teks-tidak-aman)

/** Text the gate stores and sends up: no HTML characters, no control characters. */
const clean = (s: z.ZodString) => safeText(s).refine((t) => !CONTROL.test(t), "UNSAFE_TEXT");
const qty = z
  .number()
  .positive()
  .max(QTY_MAX)
  .refine((n) => Math.abs(n * QTY_SCALE - Math.round(n * QTY_SCALE)) < ROUNDING, "INVALID_INPUT"); // at most 3 decimals
const instant = z.iso.datetime({ offset: true });
const reason = clean(z.string().max(REASON_MAX)).optional(); // missing or blank: 400 REASON_REQUIRED (document-rules)

export const documentIn = z.object({
  type: z.enum(["SPA", "LO", "DO", "SPP", "BPPK"]),
  number: clean(z.string().trim().min(1).max(NUMBER_MAX)),
  company_code: z.string().nullish(), // an SPA belongs to the company of its skid tank
  vehicle_plate: z.string().nullish(), // the skid tank of an SPA; optional for the others
  qty, // kg for bulk LPG, cylinders otherwise
  product: z.enum([BULK, "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"]),
  valid_from: instant,
  valid_to: instant,
  reason,
});
export type DocumentIn = z.infer<typeof documentIn>;

/** What an edit at the gate may change; type and number stay (they are the document). */
export const editIn = z.object({
  reason,
  company_code: z.string().optional(),
  vehicle_plate: z.string().nullable().optional(), // null: any truck of the company (an LO only)
  qty: qty.optional(),
  valid_from: instant.optional(),
  valid_to: instant.optional(),
});
export type EditIn = z.infer<typeof editIn>;

const LIST = `
  SELECT d.id, d.type, d.number, c.code AS company_code, c.name AS company_name,
         v.plate_display AS vehicle_plate, d.qty::float8 AS qty, d.uom, d.product,
         to_json(d.valid_from) #>> '{}' AS valid_from, to_json(d.valid_to) #>> '{}' AS valid_to,
         d.status, d.source, d.created_by_name, d.reason, d.cloud_checked, d.conflict,
         d.edited_by_name, d.edit_reason, to_json(d.edited_at) #>> '{}' AS edited_at,
         EXISTS (SELECT 1 FROM document_edits e WHERE e.document_id = d.id AND e.origin = 'GATE')
           AS gate_edited
  FROM documents d JOIN companies c ON c.id = d.company_id LEFT JOIN vehicles v ON v.id = d.vehicle_id
  WHERE d.deleted_at IS NULL AND ($1::uuid[] IS NULL OR d.id = ANY($1))
  ORDER BY d.valid_from DESC, d.number`;
const INSERT = `INSERT INTO documents
  (id, type, number, site_id, company_id, vehicle_id, qty, uom, product, valid_from, valid_to,
   source, created_by, created_by_name, reason, cloud_checked)
  VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'GATE', $12, $13, $14, $15)`;
// a live row holds the number: not deleted, not cancelled (a conflict row too: the number is taken)
const TAKEN = `SELECT 1 FROM documents WHERE number_key = documents_number_key($1, $2)
  AND deleted_at IS NULL AND status <> 'CANCELLED'`;

export async function listDocuments(
  q: Queryable,
  ids: string[] | null = null,
): Promise<Document[]> {
  return (await q.query<Document>(LIST, [ids])).rows;
}

export async function oneDocument(q: Queryable, id: string): Promise<Document> {
  const [doc] = await listDocuments(q, [id]);
  if (doc === undefined) throw new Problem(HTTP.NOT_FOUND, "DOCUMENT_NOT_FOUND");
  return doc;
}

function takenHere(error: unknown): boolean {
  const e = error as { code?: string; constraint?: string };
  return e.code === UNIQUE_VIOLATION && e.constraint === "uq_documents_number_key";
}

/** The number free here, then at every other SPBE when the cloud answers; whether the cloud answered. */
async function refuseTaken(q: Queryable, type: string, number: string, hand: GateHand) {
  if ((await q.query(TAKEN, [type, number])).rowCount)
    throw new Problem(HTTP.CONFLICT, "DOCUMENT_TAKEN");
  const cloud = await (hand.check ?? cekDokumen)(type, number);
  if (cloud.online && cloud.ada) {
    const where = { spbe_nama: cloud.spbe_nama ?? "-", status: cloud.status ?? "-" };
    throw new Problem(HTTP.CONFLICT, "DOCUMENT_TAKEN_CLOUD", { type, number, ...where });
  }
  return cloud.online;
}

/**
 * An SPA/LO made at the gate by hand (the cloud issues them; this is for paper the cloud does not have yet), with
 * who and why. The number must be free here and, when the cloud answers, at every SPBE; offline it is saved
 * unchecked (cloud_checked false) and the cloud marks a clash (Bentrok) when it arrives.
 */
export async function createDocument(
  pool: Pool,
  input: DocumentIn,
  hand: GateHand,
): Promise<Document> {
  const why = clearReason(input.reason);
  checkTerms(input);
  const number = input.number.toUpperCase(); // as printed on the document
  const vehicle = await usableVehicle(pool, hand.plates, input.vehicle_plate);
  const owner = await ownerOf(pool, input.type, input.company_code, vehicle);
  const name = await staffName(pool, hand.staff);
  const checked = await refuseTaken(pool, input.type, number, hand);
  const id = newId();
  try {
    await inTx(pool, async (tx) => {
      const site = await theSite(tx);
      const uom = input.product === BULK ? "KG" : "CYL";
      const terms = [input.qty, uom, input.product, input.valid_from, input.valid_to];
      const who = [hand.staff, name, why, checked];
      const where = [site.id, owner.companyId, owner.vehicleId];
      await tx.query(INSERT, [id, input.type, number, ...where, ...terms, ...who]);
      await audit(tx, hand.staff, "DOCUMENT_CREATE", { id, type: input.type, number });
    });
  } catch (error) {
    if (takenHere(error)) throw new Problem(HTTP.CONFLICT, "DOCUMENT_TAKEN"); // made meanwhile (the cloud check waits)
    throw error;
  }
  return oneDocument(pool, id);
}

/** An OPEN document taken back (entered wrong, order cancelled): the gate no longer accepts it; who did it is audited. */
export async function cancelDocument(pool: Pool, id: string, staff: string): Promise<Document> {
  await inTx(pool, async (tx) => {
    await refuseNotOpen(tx, await stored(tx, id));
    const cancel = "UPDATE documents SET status = 'CANCELLED', updated_at = now() WHERE id = $1";
    await tx.query(cancel, [id]);
    await audit(tx, staff, "DOCUMENT_CANCEL", { id });
  });
  return oneDocument(pool, id);
}

/** When the documents were last pulled from the cloud, as HH:MM on the site's clock; null before the first pull. */
export async function pulledAt(q: Queryable): Promise<{ at: string | null }> {
  const sql = "SELECT value FROM sync_state WHERE key = 'docs_pulled_at'";
  const value = (await q.query<{ value: string }>(sql)).rows[0]?.value ?? "";
  const at = new Date(value);
  if (value === "" || Number.isNaN(at.getTime())) return { at: null };
  return { at: localTime(at, (await theSite(q)).timezone) };
}
