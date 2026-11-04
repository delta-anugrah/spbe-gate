import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { fixedClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { newStaff, nowIso, passIn, refusal } from "./testing";
import { listVisits, qcIn, readingIn, recordQc, recordUnloading } from "./visits";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const PNG = // a 1x1 picture, as the signature pad sends it
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";
const clock = fixedClock("2026-11-04T10:00:00Z");
let by = ""; // the gate keeper who records them
const reading = () => ({ level_pct: 85, pressure_kgcm2: 7.2, temp_c: 29.5, by });
const qc = () => ({
  samples: [{ weight_kg: 8.1, leak_ok: true }],
  agent_rep_name: "Budi Santoso",
  signature_png: PNG,
  by,
});

beforeAll(async () => {
  by = (await newStaff("GATE_KEEPER", "246802")).id;
});
afterAll(() => db().end());

describe("Proses records", () => {
  it("takes the unloading readings of a skid tank, START before END, each once, by its staff", async () => {
    const { visit } = await passIn("RECEIVING", nowIso());

    const endFirst = await refusal(recordUnloading(db(), visit, { phase: "END", ...reading() }));
    await recordUnloading(db(), visit, { phase: "START", ...reading() });
    const twice = await refusal(recordUnloading(db(), visit, { phase: "START", ...reading() }));
    const end = { phase: "END" as const, ...reading(), level_pct: 12.5 };
    const done = await recordUnloading(db(), visit, end);
    const staff = "SELECT DISTINCT user_id FROM unloading_params WHERE visit_id = $1";

    expect(endFirst).toEqual([409, "START_FIRST"]);
    expect(twice).toEqual([409, "ALREADY_RECORDED"]);
    expect(done.unloading.map((r) => [r.phase, r.level_pct])).toEqual([
      ["START", 85],
      ["END", 12.5],
    ]);
    expect((await db().query(staff, [visit])).rows).toEqual([{ user_id: by }]);
  });

  it("takes the QC of an agent truck with its signature, a PNG under the data dir", async () => {
    const { visit } = await passIn("DISPATCH", nowIso());
    const files = { dataDir: await mkdtemp(join(tmpdir(), "spbe-qc-")), clock };

    const done = await recordQc(db(), visit, qc(), files);
    const sql = "SELECT signature_ref, user_id FROM qc_samplings WHERE visit_id = $1";
    const row = (await db().query<{ signature_ref: string; user_id: string }>(sql, [visit]))
      .rows[0];
    const ref = row?.signature_ref ?? "";
    const again = await refusal(recordQc(db(), visit, qc(), files));

    expect(done.qc).toMatchObject({ agent_rep_name: "Budi Santoso", samples: qc().samples });
    expect(row?.user_id).toBe(by);
    expect(ref).toMatch(/^signatures\/2026\/11\/04\/[0-9a-f-]+\.png$/);
    expect((await readFile(join(files.dataDir, ref))).subarray(1, 4).toString()).toBe("PNG");
    expect(again).toEqual([409, "ALREADY_RECORDED"]);
  });

  it("refuses records that do not fit the visit", async () => {
    const receiving = await passIn("RECEIVING", nowIso());
    const closed = await passIn("DISPATCH", nowIso());
    await db().query("UPDATE visits SET state = 'COMPLETED' WHERE id = $1", [closed.visit]);
    const files = { dataDir: tmpdir(), clock };
    const start = { phase: "START" as const, ...reading() };
    const notPng = { ...qc(), signature_png: "data:image/png;base64,bm90IGEgcG5n" };

    expect(await refusal(recordQc(db(), receiving.visit, qc(), files))).toEqual([
      409,
      "NOT_DISPATCH",
    ]);
    expect(await refusal(recordUnloading(db(), closed.visit, start))).toEqual([
      409,
      "VISIT_CLOSED",
    ]);
    expect(await refusal(recordUnloading(db(), NOBODY, start))).toEqual([404, "UNKNOWN_VISIT"]);
    expect(await refusal(recordQc(db(), receiving.visit, notPng, files))).toEqual([
      422,
      "BAD_SIGNATURE",
    ]);
    expect(readingIn.safeParse({ ...start, level_pct: 120 }).success).toBe(false); // a percentage
    expect(qcIn.safeParse({ ...qc(), samples: [] }).success).toBe(false);
  });

  it("lists the vehicles inside, newest first, and the others when asked", async () => {
    const left = await passIn("RECEIVING", nowIso());
    const inside = await passIn("DISPATCH", nowIso());
    await db().query("UPDATE visits SET state = 'COMPLETED' WHERE id = $1", [left.visit]);

    const now = await listVisits(db(), { state: "IN_SITE" });
    const received = await listVisits(db(), { state: "ALL", flow: "RECEIVING" });

    expect(now.find((v) => v.id === inside.visit)).toMatchObject({
      flow: "DISPATCH",
      state: "IN_SITE",
      plate: inside.plate,
      company: "PT Agen Elpiji Sejahtera",
      document: null,
      unloading: [],
      qc: null,
      transaction: null,
      flags: [],
    });
    expect(now.map((v) => v.id)).not.toContain(left.visit);
    expect(received.map((v) => v.id)).toContain(left.visit);
    expect(received.map((v) => v.id)).not.toContain(inside.visit);
  });
});
