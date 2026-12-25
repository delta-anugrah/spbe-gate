import "server-only";

import { newId } from "@spbe-gate/core";
import type { Pool, PoolClient } from "pg";

import type { Document, DocumentEdit } from "../lib/api";
import { localTime } from "../lib/days";
import { inTx, type Queryable } from "./db";
import {
  checkTerms,
  clearReason,
  type GateHand,
  ownerOf,
  refuseNotOpen,
  refuseTruckInside,
  staffName,
  type Stored,
  stored,
  usableVehicle,
  type VehicleRow,
} from "./document-rules";
import { type CancelIn, type EditIn, oneDocument } from "./documents";
import { HTTP, Problem } from "./http";
import { audit } from "./roles";
import { theSite } from "./site";

type Change = { field: string; lama: string; baru: string };
type Next = { qty: number; valid_from: string; valid_to: string };
type Owned = {
  companyId: string;
  vehicleId: string | null;
  skidTank: boolean;
  company: string;
  plate: string | null;
};

const VEHICLE = "SELECT id, type, company_id FROM vehicles WHERE id = $1";
const UPDATE = `UPDATE documents SET company_id = $2, vehicle_id = $3, qty = $4, valid_from = $5,
    valid_to = $6, edited_by = $7, edited_by_name = $8, edit_reason = $9, edited_id = $10,
    edited_at = now(), updated_at = now()
  WHERE id = $1`;
const CANCEL = `UPDATE documents SET status = 'CANCELLED', edited_by = $2, edited_by_name = $3,
    edit_reason = $4, edited_id = $5, edited_at = now(), updated_at = now()
  WHERE id = $1`;
const HISTORY = `INSERT INTO document_edits (id, document_id, by_staff, by_name, origin, reason, changes)
  VALUES ($1, $2, $3, $4, 'GATE', $5, $6)`;

/** A day and time as the history shows it (dd-mm-yyyy HH:MM on the site's clock), like the cloud's _tampil. */
function shownTime(value: string, timeZone: string): string {
  const at = new Date(value);
  const day = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  })
    .format(at)
    .replaceAll("/", "-");
  return `${day} ${localTime(at, timeZone)}`;
}

/** The vehicle the edit leaves: the stored one when the plate is not touched (even if blocked since), else the typed one. */
async function vehicleAfter(
  tx: PoolClient,
  doc: Stored,
  input: EditIn,
  hand: GateHand,
): Promise<VehicleRow | null> {
  if (input.vehicle_plate === undefined && doc.vehicle_id)
    return (await tx.query<VehicleRow>(VEHICLE, [doc.vehicle_id])).rows[0] ?? null;
  const plate = input.vehicle_plate === undefined ? doc.vehicle_plate : input.vehicle_plate;
  return usableVehicle(tx, hand.plates, plate);
}

/** Whose the document is after the edit, with the company and plate as the history names them. */
async function ownedAfter(
  tx: PoolClient,
  doc: Stored,
  input: EditIn,
  hand: GateHand,
): Promise<Owned> {
  const vehicle = await vehicleAfter(tx, doc, input, hand);
  const owner = await ownerOf(tx, doc.type, input.company_code ?? doc.company_code, vehicle);
  const names = `SELECT c.code, c.name, (SELECT plate_display FROM vehicles WHERE id = $2) AS plate
    FROM companies c WHERE c.id = $1`;
  type Row = { code: string; name: string; plate: string | null };
  const [row] = (await tx.query<Row>(names, [owner.companyId, owner.vehicleId])).rows;
  return {
    ...owner,
    skidTank: vehicle?.type === "SKID_TANK",
    company: `${row?.name ?? "-"} (${row?.code ?? "-"})`,
    plate: row?.plate ?? null,
  };
}

/** What changed, in the cloud's labels; nothing changed is refused. */
function changesOf(doc: Stored, owned: Owned, next: Next, tz: string): Change[] {
  const pairs: [string, string, string][] = [
    ["Perusahaan", `${doc.company_name} (${doc.company_code})`, owned.company],
    ["Plat", doc.vehicle_plate ?? "-", owned.plate ?? "-"],
    ["Jumlah", String(doc.qty), String(next.qty)],
    ["Berlaku mulai", shownTime(doc.valid_from, tz), shownTime(next.valid_from, tz)],
    ["Berlaku sampai", shownTime(doc.valid_to, tz), shownTime(next.valid_to, tz)],
  ];
  const changes = pairs
    .filter(([, lama, baru]) => lama !== baru)
    .map(([field, lama, baru]) => ({ field, lama, baru }));
  if (changes.length === 0) throw new Problem(HTTP.UNPROCESSABLE, "NO_CHANGE");
  return changes;
}

/** An OPEN document changed at the gate with a clear reason: the row keeps who, why and when (the outbox's snapshot), document_edits what changed in the cloud's labels. */
export async function editDocument(
  pool: Pool,
  id: string,
  input: EditIn,
  hand: GateHand,
): Promise<Document> {
  const why = clearReason(input.reason);
  const name = await staffName(pool, hand.staff);
  await inTx(pool, async (tx) => {
    const doc = await stored(tx, id);
    await refuseNotOpen(tx, doc);
    const next: Next = {
      qty: input.qty ?? doc.qty,
      valid_from: input.valid_from ?? doc.valid_from,
      valid_to: input.valid_to ?? doc.valid_to,
    };
    const tz = (await theSite(tx)).timezone;
    const owned = await ownedAfter(tx, doc, input, hand);
    checkTerms({ type: doc.type, product: doc.product, ...next }, tz, owned.skidTank);
    const changes = changesOf(doc, owned, next, tz);
    const row = [id, owned.companyId, owned.vehicleId, next.qty, next.valid_from, next.valid_to];
    const editId = newId(); // goes up as edit_id: the cloud names its history row by it
    await tx.query(UPDATE, [...row, hand.staff, name, why, editId]);
    await tx.query(HISTORY, [editId, id, hand.staff, name, why, JSON.stringify(changes)]);
    await audit(tx, hand.staff, "DOCUMENT_EDIT", { id, fields: changes.map((c) => c.field) });
  });
  return oneDocument(pool, id);
}

/** An OPEN gate-made document taken back with a clear reason, kept like an edit so the reason reaches the cloud; a CLOUD one is cancelled in BPT Auto only. */
export async function cancelDocument(
  pool: Pool,
  id: string,
  input: CancelIn,
  staff: string,
): Promise<Document> {
  const why = clearReason(input.reason);
  const name = await staffName(pool, staff);
  await inTx(pool, async (tx) => {
    const doc = await stored(tx, id);
    if (doc.source !== "GATE") throw new Problem(HTTP.CONFLICT, "DOCUMENT_CLOUD_CANCEL");
    await refuseNotOpen(tx, doc);
    const editId = newId();
    await tx.query(CANCEL, [id, staff, name, why, editId]);
    const changes = [{ field: "Status", lama: "Belum dipakai", baru: "Dibatalkan" }];
    await tx.query(HISTORY, [editId, id, staff, name, why, JSON.stringify(changes)]);
    await audit(tx, staff, "DOCUMENT_CANCEL", { id });
  });
  return oneDocument(pool, id);
}

/** Soft delete of either origin, a Developer's (lib/features): the outbox tells the cloud, past visits keep it; refused while a truck is inside on it. */
export async function deleteDocument(pool: Pool, id: string, staff: string): Promise<void> {
  await inTx(pool, async (tx) => {
    const doc = await stored(tx, id);
    await refuseTruckInside(tx, id);
    const sql = "UPDATE documents SET deleted_at = now(), updated_at = now() WHERE id = $1";
    await tx.query(sql, [id]);
    await audit(tx, staff, "DOCUMENT_DELETED", { id, type: doc.type, source: doc.source });
  });
}

/** A document's edits, newest first, from both origins (the cloud's arrive with its pull). */
export async function documentHistory(q: Queryable, id: string): Promise<DocumentEdit[]> {
  const sql = `SELECT id, to_json(at) #>> '{}' AS at, by_name, origin, reason, changes
    FROM document_edits WHERE document_id = $1 ORDER BY at DESC, id DESC`;
  return (await q.query<DocumentEdit>(sql, [id])).rows;
}
