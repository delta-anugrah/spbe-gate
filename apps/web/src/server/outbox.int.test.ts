import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { fixedClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { companyIn, createCompany, deleteCompany, renameCompany } from "./companies";
import { licenseIn, setLicense } from "./crews";
import { db } from "./db";
import { cancelDocument } from "./document-edits";
import { createDocument, documentIn, TABLET_REASON } from "./documents";
import { parse } from "./http";
import { newCrew, newStaff, nowIso, passIn, refusal, testPlates, unique } from "./testing";
import { createVehicle, deleteVehicle, setDetails } from "./vehicles";
import { qcIn, recordQc, recordUnloading } from "./visits";

type Row = { kind: string; seq: string; payload: Record<string, unknown> };

const PNG = // a 1x1 picture, as the signature pad sends it
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";
const UNSAFE = [422, "UNSAFE_TEXT"];
const clock = fixedClock("2026-11-04T10:00:00Z");
let by = "";

async function outboxOf(id: string): Promise<Row[]> {
  const sql = "SELECT kind, seq, payload FROM outbox WHERE payload->>'id' = $1 ORDER BY seq";
  return (await db().query<Row>(sql, [id])).rows;
}

async function outboxCount(): Promise<number> {
  return Number((await db().query<{ n: string }>("SELECT count(*) AS n FROM outbox")).rows[0]?.n);
}

const kinds = (rows: Row[]) => rows.map((r) => r.kind);
const doc = (number: string) => ({
  type: "SPA" as const,
  number,
  vehicle_plate: "",
  qty: 8000,
  product: "LPG_BULK" as const,
  valid_from: "2026-11-01T00:00:00Z",
  valid_to: "2026-12-01T00:00:00Z",
  reason: "SPA kertas dari transportir",
});
const offline = () => Promise.resolve({ online: false as const });

beforeAll(async () => {
  by = (await newStaff("GATE_KEEPER", "135790")).id;
});
afterAll(() => db().end());

describe("one outbox row per web write", () => {
  it("companies: create, rename and delete each leave one row, in the contract shape", async () => {
    const company = await createCompany(db(), { name: `PT Outbox ${unique()}`, kind: "AGENT" });
    await renameCompany(db(), company.id, { name: `${company.name} Baru` });
    await deleteCompany(db(), company.id);
    const rows = await outboxOf(company.id);

    expect(kinds(rows)).toEqual(["companies", "companies", "companies"]);
    expect(Object.keys(rows[0]?.payload ?? {}).sort()).toEqual(
      ["id", "created_at", "updated_at", "deleted_at", "code", "name", "kind"].sort(),
    );
    expect(rows[1]?.payload.name).toBe(`${company.name} Baru`);
    expect(rows[2]?.payload.deleted_at).not.toBeNull();
    expect(BigInt(rows[0]?.seq ?? 0) < BigInt(rows[2]?.seq ?? 0)).toBe(true);
  });

  it("vehicles: create, details and delete each leave one row, capacity as text or null", async () => {
    const vehicle = await createVehicle(
      db(),
      { plate: `T ${unique()}`, type: "SKID_TANK", company_code: "TRP-001" },
      testPlates,
    );
    await setDetails(db(), vehicle.id, {
      status: "ACTIVE",
      kir_valid_until: null,
      capacity: 15000,
    });
    await deleteVehicle(db(), vehicle.id);
    const rows = await outboxOf(vehicle.id);

    expect(kinds(rows)).toEqual(["vehicles", "vehicles", "vehicles"]);
    expect(rows[0]?.payload.capacity_kg).toBeNull();
    expect(typeof rows[1]?.payload.capacity_kg).toBe("string");
    expect(rows[2]?.payload.deleted_at).not.toBeNull();
  });

  it("documents: create and cancel each leave one row, the cancel as CANCELLED", async () => {
    const vehicle = await createVehicle(
      db(),
      { plate: `T ${unique()}`, type: "SKID_TANK", company_code: "TRP-001" },
      testPlates,
    );
    const created = await createDocument(
      db(),
      { ...doc(`SPA-${unique()}`), vehicle_plate: vehicle.plate },
      { staff: by, plates: testPlates, check: offline },
    );
    await cancelDocument(db(), created.id, { reason: "Order dibatalkan agen" }, by);
    const rows = await outboxOf(created.id);

    expect(kinds(rows)).toEqual(["documents", "documents"]);
    expect(rows[0]?.payload.status).toBe("OPEN");
    expect(rows[1]?.payload.status).toBe("CANCELLED");
  });

  // bpt contract v1 section 11 (migration 0004): the cloud keeps no proses records, crews or transactions
  it("proses records: unloading and QC stay on the PC", async () => {
    const receiving = await passIn("RECEIVING", nowIso());
    await recordUnloading(db(), receiving.visit, {
      phase: "START",
      level_pct: 80,
      pressure_kgcm2: 7,
      temp_c: 29,
      by,
    });
    const unloading = (
      await db().query<{ id: string }>("SELECT id FROM unloading_params WHERE visit_id = $1", [
        receiving.visit,
      ])
    ).rows;
    const dispatch = await passIn("DISPATCH", nowIso());
    const files = { dataDir: await mkdtemp(join(tmpdir(), "spbe-ob-")), clock };
    const qc = { samples: [{ weight_kg: 8, leak_ok: true }], agent_rep_name: "Budi", by };
    await recordQc(db(), dispatch.visit, { ...qc, signature_png: PNG }, files);
    const qcRows = (
      await db().query<{ id: string }>("SELECT id FROM qc_samplings WHERE visit_id = $1", [
        dispatch.visit,
      ])
    ).rows;

    expect(unloading).toHaveLength(1);
    expect(qcRows).toHaveLength(1);
    expect(await outboxOf(unloading[0]?.id ?? "")).toEqual([]);
    expect(await outboxOf(qcRows[0]?.id ?? "")).toEqual([]);
  });

  // migration 0027 (daftar tablet): a crew goes up by name, its licence and face never
  it("crews: go up as awak, a licence change carries no licence", async () => {
    const id = await newCrew();
    await setLicense(db(), id, { license_no: "1234567890123", license_valid_until: "2030-01-01" });
    const rows = await outboxOf(id);

    expect(rows.length).toBeGreaterThan(0);
    expect(new Set(kinds(rows))).toEqual(new Set(["crews"]));
    for (const row of rows) {
      expect(JSON.stringify(row.payload)).not.toContain("1234567890123");
      expect(Object.keys(row.payload)).not.toContain("license_no");
    }
  });

  it("documents: with tablet_register on, a blank reason is stored as the tablet's text", async () => {
    const on =
      "INSERT INTO gate_settings (key, enabled) VALUES ('tablet_register', true) ON CONFLICT (key) DO UPDATE SET enabled = true";
    const vehicle = await createVehicle(
      db(),
      { plate: `T ${unique()}`, type: "SKID_TANK", company_code: "TRP-001" },
      testPlates,
    );
    const body = { ...doc(`SPA-${unique()}`), vehicle_plate: vehicle.plate, reason: "" };
    const hand = { staff: by, plates: testPlates, check: offline };
    expect(await refusal(createDocument(db(), body, hand))).toEqual([400, "REASON_REQUIRED"]);
    await db().query(on);
    try {
      expect((await createDocument(db(), body, hand)).reason).toBe(TABLET_REASON);
    } finally {
      await db().query("DELETE FROM gate_settings WHERE key = 'tablet_register'");
    }
  });
});

describe("free text refuses HTML characters", () => {
  it("refuses them in a company name, a document number, a QC name and a licence number", async () => {
    const before = await outboxCount();
    const refused = async (work: () => unknown) => refusal(Promise.resolve().then(work));
    const results = [
      await refused(() => parse(companyIn, { name: "PT <b>", kind: "AGENT" })),
      await refused(() => parse(documentIn, doc("SPA<1"))), // the cloud's rule: ' is fine, < is not
      await refused(() =>
        parse(qcIn, {
          samples: [{ weight_kg: 8, leak_ok: true }],
          agent_rep_name: "A & B",
          signature_png: PNG,
        }),
      ),
      await refused(() => parse(licenseIn, { license_no: "B`1", license_valid_until: null })),
    ];

    expect(results).toEqual([UNSAFE, UNSAFE, UNSAFE, UNSAFE]);
    expect(await outboxCount()).toBe(before);
  });

  it("still says INVALID_INPUT for other mistakes, and accepts plain text", () => {
    expect(() => parse(companyIn, { name: "PT", kind: "AGENT" })).toThrowError("INVALID_INPUT");
    expect(parse(companyIn, { name: "PT Biasa-1 (Persero)", kind: "AGENT" }).name).toBe(
      "PT Biasa-1 (Persero)",
    );
  });
});
