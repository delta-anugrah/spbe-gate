import { systemClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import type { CekDokumen } from "./agen";
import { db } from "./db";
import { documentHistory, editDocument } from "./document-edits";
import {
  cancelDocument,
  createDocument,
  type DocumentIn,
  type EditIn,
  listDocuments,
  pulledAt,
} from "./documents";
import { Problem } from "./http";
import { newStaff, passIn, refusal, testPlates, unique } from "./testing";
import { createVehicle } from "./vehicles";

const DAY_MS = 86_400_000;
const NOBODY = "0190f000-0000-7000-8000-000000000000";
const REASON = "LO kertas dari agen, cloud belum ada";
const now = systemClock.now().getTime();
const valid = {
  valid_from: new Date(now - DAY_MS).toISOString(),
  valid_to: new Date(now + DAY_MS).toISOString(),
};
let skidTank = "";
let truck = "";
let staff = { id: "", name: "" };

const offline = (): Promise<CekDokumen> => Promise.resolve({ online: false });
const online = (ada: boolean) => (): Promise<CekDokumen> =>
  Promise.resolve({
    online: true,
    ada,
    di_spbe_ini: false,
    status: ada ? "IN_USE" : null,
    spbe_nama: ada ? "SPBE Cianjur" : null,
  });

const spa = (over: Partial<DocumentIn> = {}): DocumentIn => ({
  type: "SPA",
  number: `spa-${unique()}`,
  vehicle_plate: skidTank,
  qty: 15000,
  product: "LPG_BULK",
  reason: REASON,
  ...valid,
  ...over,
});
const lo = (over: Partial<DocumentIn> = {}): DocumentIn => ({
  type: "LO",
  number: `LO-${unique()}`,
  company_code: "AGT-001",
  qty: 560,
  product: "LPG_3KG",
  reason: REASON,
  ...valid,
  ...over,
});
const make = (input: DocumentIn, check = offline) =>
  createDocument(db(), input, { staff: staff.id, plates: testPlates, check });
const edit = (id: string, input: EditIn) =>
  editDocument(db(), id, input, { staff: staff.id, plates: testPlates });

async function rowsWithNumber(type: string, number: string): Promise<number> {
  const sql =
    "SELECT count(*)::int AS n FROM documents WHERE number_key = documents_number_key($1, $2)";
  return (await db().query<{ n: number }>(sql, [type, number])).rows[0]?.n ?? -1;
}

async function audits(action: string, id: string): Promise<{ by: string }[]> {
  const sql = `SELECT "by" FROM audit_akses WHERE action = $1 AND detail->>'id' = $2`;
  return (await db().query<{ by: string }>(sql, [action, id])).rows;
}

beforeAll(async () => {
  const add = (type: "SKID_TANK" | "AGENT_TRUCK", company_code: string) =>
    createVehicle(db(), { plate: `T ${unique()}`, type, company_code }, testPlates);
  skidTank = (await add("SKID_TANK", "TRP-001")).plate;
  truck = (await add("AGENT_TRUCK", "AGT-001")).plate;
  staff = await newStaff("GATE_KEEPER", "135790");
});
afterAll(() => db().end());

describe("documents made at the gate", () => {
  it("enters an SPA for a skid tank, of its company, the number as printed", async () => {
    const input = spa();
    const doc = await make(input);

    expect(doc).toMatchObject({
      type: "SPA",
      number: input.number.toUpperCase(),
      company_code: "TRP-001",
      vehicle_plate: skidTank,
      qty: 15000,
      uom: "KG",
      status: "OPEN",
    });
    expect(Date.parse(doc.valid_from)).toBe(Date.parse(valid.valid_from));
    expect((await listDocuments(db())).map((d) => d.id)).toContain(doc.id);
  });

  it("offline: stores it as made at the gate, by whom and why, not checked by the cloud", async () => {
    const doc = await make(lo());

    expect(doc).toMatchObject({
      company_code: "AGT-001",
      vehicle_plate: null,
      qty: 560,
      uom: "CYL",
      source: "GATE",
      created_by_name: staff.name,
      reason: REASON,
      cloud_checked: false,
      conflict: false,
    });
    expect(await audits("DOCUMENT_CREATE", doc.id)).toEqual([{ by: staff.id }]);
  });

  it("online and free: checked by the cloud", async () => {
    expect((await make(lo(), online(false))).cloud_checked).toBe(true);
  });

  it("online and taken: 409 DOCUMENT_TAKEN_CLOUD with where, and no row", async () => {
    const input = lo();
    const error = await make(input, online(true)).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(Problem);
    expect([(error as Problem).status, (error as Problem).reason]).toEqual([
      409,
      "DOCUMENT_TAKEN_CLOUD",
    ]);
    expect((error as Problem).extra).toMatchObject({ spbe_nama: "SPBE Cianjur", status: "IN_USE" });
    expect(await rowsWithNumber("LO", input.number)).toBe(0);
  });

  it("needs a clear reason", async () => {
    expect(await refusal(make(lo({ reason: undefined })))).toEqual([400, "REASON_REQUIRED"]);
    expect(await refusal(make(lo({ reason: "   " })))).toEqual([400, "REASON_REQUIRED"]);
    expect(await refusal(make(lo({ reason: "aaaaaaaaaa" })))).toEqual([422, "REASON_UNCLEAR"]);
    expect(await refusal(make(lo({ reason: "terlalu" })))).toEqual([422, "REASON_UNCLEAR"]);
  });

  it("refuses a document the gate could not match", async () => {
    const taken = spa();
    await make(taken);
    const cases: [DocumentIn, [number, string]][] = [
      [spa({ valid_from: valid.valid_to, valid_to: valid.valid_from }), [422, "BAD_VALIDITY"]],
      [spa({ valid_to: "2100-01-01T00:00:00Z" }), [422, "BAD_VALIDITY"]],
      [spa({ product: "LPG_3KG" }), [422, "PRODUCT_MISMATCH"]],
      [lo({ product: "LPG_BULK" }), [422, "PRODUCT_MISMATCH"]],
      [spa({ vehicle_plate: truck }), [422, "SPA_NEEDS_SKID_TANK"]],
      [spa({ vehicle_plate: "-" }), [422, "UNKNOWN_VEHICLE"]],
      [lo({ company_code: "TRP-001" }), [422, "LO_NEEDS_AGENT"]],
      [lo({ company_code: "NONE" }), [422, "UNKNOWN_COMPANY"]],
      [lo({ vehicle_plate: skidTank }), [422, "VEHICLE_COMPANY_MISMATCH"]],
      // the number's key folds case and spaces (documents_number_key)
      [{ ...taken, number: ` ${taken.number.toUpperCase()}  ` }, [409, "DOCUMENT_TAKEN"]],
    ];

    for (const [input, expected] of cases) expect(await refusal(make(input))).toEqual(expected);
  });

  it("answers a number taken while the cloud was asked with 409 DOCUMENT_TAKEN, not a crash", async () => {
    const input = lo();
    const racing = async (): Promise<CekDokumen> => {
      await make({ ...input });
      return { online: false };
    };
    expect(await refusal(make(input, racing))).toEqual([409, "DOCUMENT_TAKEN"]);
    expect(await rowsWithNumber("LO", input.number)).toBe(1);
  });

  it("lets a cancelled number be made again", async () => {
    const first = await make(lo());
    await cancelDocument(db(), first.id, staff.id);
    expect((await make(lo({ number: first.number }))).status).toBe("OPEN");
  });
});

describe("cancel", () => {
  it("cancels an OPEN document once, and records who did", async () => {
    const doc = await make(lo());
    const cancelled = await cancelDocument(db(), doc.id, staff.id);

    expect(cancelled.status).toBe("CANCELLED");
    expect(await audits("DOCUMENT_CANCEL", doc.id)).toEqual([{ by: staff.id }]);
    expect(await refusal(cancelDocument(db(), doc.id, staff.id))).toEqual([
      409,
      "DOCUMENT_CANCELLED",
    ]);
    expect(await refusal(cancelDocument(db(), NOBODY, staff.id))).toEqual([
      404,
      "DOCUMENT_NOT_FOUND",
    ]);
  });
});

describe("edit at the gate", () => {
  it("changes an OPEN document, keeps who, why and when, and a history row in labels", async () => {
    const doc = await make(lo());
    const edited = await edit(doc.id, { qty: 600, reason: "Salah ketik jumlah tabung" });

    expect(edited).toMatchObject({
      qty: 600,
      edited_by_name: staff.name,
      edit_reason: "Salah ketik jumlah tabung",
      gate_edited: true,
    });
    expect(edited.edited_at).not.toBeNull();
    const [entry] = await documentHistory(db(), doc.id);
    expect(entry).toMatchObject({
      by_name: staff.name,
      origin: "GATE",
      reason: "Salah ketik jumlah tabung",
      changes: [{ field: "Jumlah", lama: "560", baru: "600" }],
    });
    expect(await audits("DOCUMENT_EDIT", doc.id)).toEqual([{ by: staff.id }]);
  });

  it("moves an LO to one truck of its agent, then back to every truck", async () => {
    const doc = await make(lo());
    const one = await edit(doc.id, { vehicle_plate: truck, reason: "Hanya untuk truk ini" });
    expect(one.vehicle_plate).toBe(truck);
    const all = await edit(doc.id, { vehicle_plate: null, reason: "Kembali untuk semua truk" });
    expect(all.vehicle_plate).toBeNull();
    const [last] = await documentHistory(db(), doc.id);
    expect(last?.changes).toEqual([{ field: "Plat", lama: truck, baru: "-" }]);
  });

  it("refuses an edit without a change or a clear reason", async () => {
    const doc = await make(lo());
    expect(await refusal(edit(doc.id, { qty: 560, reason: "Tidak ada yang berubah" }))).toEqual([
      422,
      "NO_CHANGE",
    ]);
    expect(await refusal(edit(doc.id, { qty: 600, reason: "aaaaaaaaaa" }))).toEqual([
      422,
      "REASON_UNCLEAR",
    ]);
    expect(await refusal(edit(doc.id, { qty: 600, reason: "" }))).toEqual([400, "REASON_REQUIRED"]);
    expect(
      await refusal(edit(doc.id, { valid_to: valid.valid_from, reason: "Mundurkan tanggal" })),
    ).toEqual([422, "BAD_VALIDITY"]);
  });

  it("refuses an IN_USE document, naming the truck and since when", async () => {
    const doc = await make(lo());
    const pass = await passIn("DISPATCH", "2026-12-16T03:04:00Z");
    await db().query("UPDATE visits SET document_id = $1 WHERE id = $2", [doc.id, pass.visit]);
    await db().query("UPDATE documents SET status = 'IN_USE' WHERE id = $1", [doc.id]);
    const error = await edit(doc.id, { qty: 600, reason: "Salah ketik jumlah" }).catch(
      (e: unknown) => e,
    );

    expect((error as Problem).reason).toBe("DOCUMENT_IN_USE");
    expect((error as Problem).extra).toEqual({ plate: pass.plate, since: "10:04" });
    expect(await refusal(cancelDocument(db(), doc.id, staff.id))).toEqual([409, "DOCUMENT_IN_USE"]);
  });

  it("refuses a CONSUMED or CANCELLED document", async () => {
    const used = await make(lo());
    await db().query("UPDATE documents SET status = 'CONSUMED' WHERE id = $1", [used.id]);
    expect(await refusal(edit(used.id, { qty: 1, reason: "Salah ketik jumlah" }))).toEqual([
      409,
      "DOCUMENT_CONSUMED",
    ]);
    const gone = await make(lo());
    await cancelDocument(db(), gone.id, staff.id);
    expect(await refusal(edit(gone.id, { qty: 1, reason: "Salah ketik jumlah" }))).toEqual([
      409,
      "DOCUMENT_CANCELLED",
    ]);
  });

  it("queues one outbox row per edit, each with its own payload", async () => {
    const doc = await make(lo());
    await edit(doc.id, { qty: 600, reason: "Salah ketik jumlah tabung" });
    await edit(doc.id, { qty: 610, reason: "Ditambah sepuluh tabung" });
    const sql = "SELECT payload FROM outbox WHERE payload->>'id' = $1 ORDER BY seq";
    const rows = (await db().query<{ payload: Record<string, unknown> }>(sql, [doc.id])).rows;

    expect(rows.map((r) => r.payload.qty)).toEqual(["560.000", "600.000", "610.000"]);
    expect(rows[2]?.payload).toMatchObject({
      source: "GATE",
      edited_by_name: staff.name,
      edit_reason: "Ditambah sepuluh tabung",
    });
    expect(rows[2]?.payload).not.toHaveProperty("edited_by");
  });
});

describe("pulled at", () => {
  it("is null before the first pull, then the site's wall time", async () => {
    const set = "UPDATE sync_state SET value = $1 WHERE key = 'docs_pulled_at'";
    await db().query(set, [""]);
    expect(await pulledAt(db())).toEqual({ at: null });
    await db().query(set, ["2026-12-16T03:04:05+00:00"]);
    expect(await pulledAt(db())).toEqual({ at: "10:04" });
  });
});
