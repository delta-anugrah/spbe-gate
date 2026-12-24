import { newId, systemClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { deleteDocument } from "./document-edits";
import { createDocument, listDocuments } from "./documents";
import { deletePass, deleteVisit, logbook } from "./logbook";
import {
  allowed,
  attemptOnly,
  newStaff,
  passIn,
  passOut,
  refusal,
  testPlates,
  unique,
} from "./testing";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
let staff = "";

beforeAll(async () => {
  staff = (await newStaff("DEVELOPER", "246801")).id;
});
afterAll(() => db().end());

async function newLo(number = `LO-${unique()}`): Promise<string> {
  const input = {
    type: "LO" as const,
    number,
    company_code: "AGT-001",
    qty: 560,
    product: "LPG_3KG" as const,
    reason: "LO uji untuk dihapus lagi",
    valid_from: "2026-01-01T00:00:00Z",
    valid_to: "2027-01-01T00:00:00Z",
  };
  const check = () => Promise.resolve({ online: false as const });
  return (await createDocument(db(), input, { staff, plates: testPlates, check })).id;
}

/** The last thing the outbox tells the cloud about a row. */
async function sent(id: string): Promise<{ kind: string; deleted: boolean } | undefined> {
  const sql = `SELECT kind, payload->>'deleted_at' IS NOT NULL AS deleted FROM outbox
    WHERE payload->>'id' = $1 ORDER BY seq DESC LIMIT 1`;
  return (await db().query<{ kind: string; deleted: boolean }>(sql, [id])).rows[0];
}

async function audited(action: string, id: string): Promise<string[]> {
  const sql = `SELECT "by" FROM audit_akses WHERE action = $1 AND detail->>'id' = $2`;
  return (await db().query<{ by: string }>(sql, [action, id])).rows.map((r) => r.by);
}

const set = (sql: string, ...values: string[]) => db().query(sql, values);

describe("deleting a document", () => {
  it("hides one of either origin, tells the cloud, audits who, and frees its number", async () => {
    const number = `LO-${unique()}`;
    const gate = await newLo(number);
    const cloud = await newLo();
    await set("UPDATE documents SET source = 'CLOUD', status = 'CONSUMED' WHERE id = $1", cloud);
    for (const id of [gate, cloud]) {
      await deleteDocument(db(), id, staff);
      expect(await sent(id)).toEqual({ kind: "documents", deleted: true });
      expect(await audited("DOCUMENT_DELETED", id)).toEqual([staff]);
    }
    const ids = (await listDocuments(db())).map((d) => d.id);
    expect(ids).not.toContain(gate);
    expect(ids).not.toContain(cloud);
    expect(await newLo(number)).not.toBe(gate);
    expect(await refusal(deleteDocument(db(), gate, staff))).toEqual([404, "DOCUMENT_NOT_FOUND"]);
  });

  it("refuses one a truck is inside on, and lets it go once that visit was cancelled", async () => {
    const id = await newLo();
    const pass = await passIn("DISPATCH", "2026-07-01T02:00:00Z");
    await set("UPDATE documents SET status = 'IN_USE' WHERE id = $1", id);
    await set("UPDATE visits SET document_id = $2 WHERE id = $1", pass.visit, id);
    expect(await refusal(deleteDocument(db(), id, staff))).toEqual([409, "DOCUMENT_IN_USE"]);
    await set("UPDATE visits SET state = 'CANCELLED' WHERE id = $1", pass.visit);
    await deleteDocument(db(), id, staff);
    expect(await audited("DOCUMENT_DELETED", id)).toEqual([staff]);
  });
});

describe("deleting from the logbook", () => {
  it("hides a finished visit with its passes and overrides, and tells the cloud", async () => {
    const pass = await passIn("RECEIVING", "2026-07-02T02:00:00Z");
    expect(await refusal(deleteVisit(db(), pass.visit, staff))).toEqual([409, "VISIT_INSIDE"]);
    const out = await passOut(pass, "2026-07-02T03:00:00Z", "PASSED");
    await allowed(out);
    await deleteVisit(db(), pass.visit, staff);

    const book = await logbook(db(), "2026-07-02", systemClock);
    expect(book.visits.map((v) => v.id)).not.toContain(pass.visit);
    const passes = book.attempts.map((a) => a.id);
    expect(passes).not.toContain(pass.attempt);
    expect(passes).not.toContain(out);
    expect(await sent(pass.visit)).toEqual({ kind: "visits", deleted: true });
    const sql = "SELECT id FROM overrides WHERE attempt_id = $1";
    const [override] = (await db().query<{ id: string }>(sql, [out])).rows;
    expect(await sent(override?.id ?? "")).toEqual({ kind: "overrides", deleted: true });
    expect(await audited("VISIT_DELETED", pass.visit)).toEqual([staff]);
    expect(await refusal(deleteVisit(db(), pass.visit, staff))).toEqual([404, "UNKNOWN_VISIT"]);
  });

  it("refuses a visit whose barrier is still open", async () => {
    const pass = await passIn("RECEIVING", "2098-01-01T02:00:00Z");
    await passOut(pass, "2098-01-01T03:00:00Z", null); // later than any other pass of OUT-1
    expect(await refusal(deleteVisit(db(), pass.visit, staff))).toEqual([409, "PASS_RUNNING"]);
  });

  it("deletes a pass without a visit, one a restart cut short too, never the running one", async () => {
    const cut = await attemptOnly("IN-1", "2099-01-01T01:00:00Z", null);
    const running = await attemptOnly("IN-1", "2099-01-01T02:00:00Z", null);
    await deletePass(db(), cut, staff);
    expect(await refusal(deletePass(db(), running, staff))).toEqual([409, "PASS_RUNNING"]);

    const { attempts } = await logbook(db(), "2099-01-01", systemClock);
    const ids = attempts.map((a) => a.id);
    expect([ids.includes(cut), ids.includes(running)]).toEqual([false, true]);
    expect(await audited("PASS_DELETED", cut)).toEqual([staff]);
  });

  it("answers 404 for a pass that has its visit, and for an unknown one", async () => {
    const pass = await passIn("RECEIVING", "2026-07-03T02:00:00Z");
    expect(await refusal(deletePass(db(), pass.attempt, staff))).toEqual([404, "UNKNOWN_PASS"]);
    expect(await refusal(deletePass(db(), NOBODY, staff))).toEqual([404, "UNKNOWN_PASS"]);
    expect(await refusal(deleteVisit(db(), newId(), staff))).toEqual([404, "UNKNOWN_VISIT"]);
  });
});
