import { systemClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import type { CekDokumen } from "./agen";
import { db } from "./db";
import { cancelDocument, documentHistory, editDocument } from "./document-edits";
import { createDocument, type DocumentIn, type EditIn, listDocuments, NO_NOTE } from "./documents";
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
const before = new Date(now - 2 * DAY_MS).toISOString(); // ends before valid_from
let skidTank = "";
let truck = "";
let staff = { id: "", name: "" };

const offline = (): Promise<CekDokumen> => Promise.resolve({ online: false });
const online = (ada: boolean, belum_lengkap?: boolean) => (): Promise<CekDokumen> =>
  Promise.resolve({
    online: true,
    ada,
    di_spbe_ini: false,
    status: ada ? "IN_USE" : null,
    spbe_nama: ada ? "SPBE Cianjur" : null,
    ...(belum_lengkap === undefined ? {} : { belum_lengkap }),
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
const CANCEL_REASON = "Nomor salah ketik di gate";
const cancel = (id: string, reason = CANCEL_REASON) =>
  cancelDocument(db(), id, { reason }, staff.id);
const fromCloud = (id: string) =>
  db().query("UPDATE documents SET source = 'CLOUD' WHERE id = $1", [id]);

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
    const { status, reason, extra } = error as Problem;
    expect([status, reason]).toEqual([409, "DOCUMENT_TAKEN_CLOUD"]);
    expect(extra).toMatchObject({ spbe_nama: "SPBE Cianjur", status: "IN_USE" });
    // an Import Excel draft the cloud has not sent yet: its own refusal; neither makes a row
    const draft = await refusal(make(input, online(true, true)));
    expect(draft).toEqual([409, "DOCUMENT_INCOMPLETE_CLOUD"]);
    expect(await rowsWithNumber("LO", input.number)).toBe(0);
  });

  it("stores its own text for a note left empty, and judges a typed one", async () => {
    expect((await make(lo({ reason: undefined }))).reason).toBe(NO_NOTE);
    expect((await make(lo({ reason: "   " }))).reason).toBe(NO_NOTE);
    expect(await refusal(make(lo({ reason: "aa" })))).toEqual([422, "REASON_UNCLEAR"]);
    expect(await refusal(make(lo({ reason: "x" })))).toEqual([422, "REASON_UNCLEAR"]);
    expect((await make(lo({ reason: "ok" }))).reason).toBe("ok"); // 2 characters: the table takes it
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
      [lo({ vehicle_plate: skidTank }), [422, "PRODUCT_MISMATCH"]],
      // the number's key folds case and spaces (documents_number_key)
      [{ ...taken, number: ` ${taken.number.toUpperCase()}  ` }, [409, "DOCUMENT_TAKEN"]],
    ];

    for (const [input, expected] of cases) expect(await refusal(make(input))).toEqual(expected);
  });

  it("judges the validity on the site's clock (WIB): one instant is fine, 2100 WIB is not", async () => {
    const at = valid.valid_from;
    expect((await make(spa({ valid_from: at, valid_to: at }))).status).toBe("OPEN"); // the cloud allows it
    // 2099-12-31 18:00 UTC is 2100-01-01 01:00 WIB; 2000-12-31 18:00 UTC is 2001-01-01 01:00 WIB
    const late = spa({ valid_to: "2099-12-31T18:00:00Z" });
    expect(await refusal(make(late))).toEqual([422, "BAD_VALIDITY"]);
    expect((await make(spa({ valid_from: "2000-12-31T18:00:00Z" }))).status).toBe("OPEN");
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
    await cancel(first.id);
    expect((await make(lo({ number: first.number }))).status).toBe("OPEN");
  });
});

describe("cancel", () => {
  it("cancels an OPEN document once, and records who did", async () => {
    const doc = await make(lo());
    const cancelled = await cancel(doc.id);

    expect(cancelled.status).toBe("CANCELLED");
    expect(await audits("DOCUMENT_CANCEL", doc.id)).toEqual([{ by: staff.id }]);
    expect(await refusal(cancel(doc.id))).toEqual([409, "DOCUMENT_CANCELLED"]);
    expect(await refusal(cancel(NOBODY))).toEqual([404, "DOCUMENT_NOT_FOUND"]);
  });

  it("needs a clear reason, and keeps it like an edit: row, history, outbox", async () => {
    const doc = await make(lo());
    const bare = cancelDocument(db(), doc.id, {}, staff.id);
    expect(await refusal(bare)).toEqual([400, "REASON_REQUIRED"]);
    expect(await refusal(cancel(doc.id, "aaaaaaaaaa"))).toEqual([422, "REASON_UNCLEAR"]);
    const cancelled = await cancel(doc.id);

    expect(cancelled).toMatchObject({ edited_by_name: staff.name, edit_reason: CANCEL_REASON });
    expect(cancelled.edited_at).not.toBeNull();
    const [entry] = await documentHistory(db(), doc.id);
    expect(entry).toMatchObject({
      by_name: staff.name,
      origin: "GATE",
      reason: CANCEL_REASON,
      changes: [{ field: "Status", lama: "Belum dipakai", baru: "Dibatalkan" }],
    });
    expect(entry?.id).toEqual(expect.any(String));
    const sql = "SELECT payload FROM outbox WHERE payload->>'id' = $1 ORDER BY seq DESC LIMIT 1";
    const [last] = (await db().query<{ payload: Record<string, unknown> }>(sql, [doc.id])).rows;
    expect(last?.payload).toMatchObject({ status: "CANCELLED", edit_reason: CANCEL_REASON });
    expect(last?.payload.edit_id).toBe(entry?.id);
  });

  it("refuses a document from the cloud: it is cancelled in BPT Auto", async () => {
    const doc = await make(lo());
    await fromCloud(doc.id);
    expect(await refusal(cancel(doc.id))).toEqual([409, "DOCUMENT_CLOUD_CANCEL"]);
    expect((await listDocuments(db(), [doc.id]))[0]?.status).toBe("OPEN");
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

  it("changes a document from the cloud too (only cancelling is the cloud's)", async () => {
    const doc = await make(lo());
    await fromCloud(doc.id);
    expect((await edit(doc.id, { qty: 570, reason: "Jumlah fisik berbeda" })).qty).toBe(570);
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
    expect(await refusal(edit(doc.id, { valid_to: before, reason: "Mundurkan tanggal" }))).toEqual([
      422,
      "BAD_VALIDITY",
    ]);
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
    expect(await refusal(cancel(doc.id))).toEqual([409, "DOCUMENT_IN_USE"]);
  });

  it("refuses a CONSUMED or CANCELLED document", async () => {
    const used = await make(lo());
    await db().query("UPDATE documents SET status = 'CONSUMED' WHERE id = $1", [used.id]);
    expect(await refusal(edit(used.id, { qty: 1, reason: "Salah ketik jumlah" }))).toEqual([
      409,
      "DOCUMENT_CONSUMED",
    ]);
    const gone = await make(lo());
    await cancel(gone.id);
    expect(await refusal(edit(gone.id, { qty: 1, reason: "Salah ketik jumlah" }))).toEqual([
      409,
      "DOCUMENT_CANCELLED",
    ]);
  });

  it("queues one outbox row per edit, each with its own payload and edit_id", async () => {
    const doc = await make(lo());
    await edit(doc.id, { qty: 600, reason: "Salah ketik jumlah tabung" });
    await edit(doc.id, { qty: 610, reason: "Ditambah sepuluh tabung" });
    await db().query("UPDATE documents SET status = 'IN_USE' WHERE id = $1", [doc.id]); // the barrier
    const sql = "SELECT payload FROM outbox WHERE payload->>'id' = $1 ORDER BY seq";
    const rows = (await db().query<{ payload: Record<string, unknown> }>(sql, [doc.id])).rows;
    const ids = (await documentHistory(db(), doc.id)).map((e) => e.id).reverse(); // oldest first

    expect(rows.map((r) => r.payload.qty)).toEqual(["560.000", "600.000", "610.000", "610.000"]);
    expect(rows.map((r) => r.payload.edit_id)).toEqual([undefined, ...ids, undefined]);
    expect(ids.every((id) => /^[0-9a-f-]{36}$/.test(id))).toBe(true); // the cloud wants lowercase
    expect(rows[2]?.payload).toMatchObject({
      source: "GATE",
      edited_by_name: staff.name,
      edit_reason: "Ditambah sepuluh tabung",
    });
    expect(rows[2]?.payload).not.toHaveProperty("edited_by");
  });
});
