import { systemClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { cancelDocument, createDocument, type DocumentIn, listDocuments } from "./documents";
import { refusal, testPlates, unique } from "./testing";
import { createVehicle } from "./vehicles";

const DAY_MS = 86_400_000;
const NOBODY = "0190f000-0000-7000-8000-000000000000";
const now = systemClock.now().getTime();
const valid = {
  valid_from: new Date(now - DAY_MS).toISOString(),
  valid_to: new Date(now + DAY_MS).toISOString(),
};
let skidTank = "";
let truck = "";

const spa = (over: Partial<DocumentIn> = {}): DocumentIn => ({
  type: "SPA",
  number: `spa-${unique()}`,
  vehicle_plate: skidTank,
  qty: 15000,
  product: "LPG_BULK",
  ...valid,
  ...over,
});
const lo = (over: Partial<DocumentIn> = {}): DocumentIn => ({
  type: "LO",
  number: `LO-${unique()}`,
  company_code: "AGT-001",
  qty: 560,
  product: "LPG_3KG",
  ...valid,
  ...over,
});

beforeAll(async () => {
  const add = (type: "SKID_TANK" | "AGENT_TRUCK", company_code: string) =>
    createVehicle(db(), { plate: `T ${unique()}`, type, company_code }, testPlates);
  skidTank = (await add("SKID_TANK", "TRP-001")).plate;
  truck = (await add("AGENT_TRUCK", "AGT-001")).plate;
});
afterAll(() => db().end());

describe("documents", () => {
  it("enters an SPA for a skid tank, of its company, the number as printed", async () => {
    const input = spa();
    const doc = await createDocument(db(), input, testPlates);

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

  it("enters an LO for every truck of an agent, in cylinders", async () => {
    const doc = await createDocument(db(), lo(), testPlates);

    expect(doc).toMatchObject({
      company_code: "AGT-001",
      vehicle_plate: null,
      qty: 560,
      uom: "CYL",
    });
  });

  it("refuses a document the gate could not match", async () => {
    const taken = spa();
    await createDocument(db(), taken, testPlates);
    const cases: [DocumentIn, [number, string]][] = [
      [spa({ valid_from: valid.valid_to, valid_to: valid.valid_from }), [422, "BAD_VALIDITY"]],
      [spa({ product: "LPG_3KG" }), [422, "PRODUCT_MISMATCH"]],
      [lo({ product: "LPG_BULK" }), [422, "PRODUCT_MISMATCH"]],
      [spa({ vehicle_plate: truck }), [422, "SPA_NEEDS_SKID_TANK"]],
      [spa({ vehicle_plate: "-" }), [422, "UNKNOWN_VEHICLE"]],
      [lo({ company_code: "TRP-001" }), [422, "LO_NEEDS_AGENT"]],
      [lo({ company_code: "NONE" }), [422, "UNKNOWN_COMPANY"]],
      [lo({ vehicle_plate: skidTank }), [422, "VEHICLE_COMPANY_MISMATCH"]],
      [{ ...taken, number: taken.number.toUpperCase() }, [409, "DOCUMENT_TAKEN"]],
    ];

    for (const [input, expected] of cases)
      expect(await refusal(createDocument(db(), input, testPlates))).toEqual(expected);
  });

  it("cancels an OPEN document, once", async () => {
    const doc = await createDocument(db(), lo(), testPlates);
    const cancelled = await cancelDocument(db(), doc.id);

    expect(cancelled.status).toBe("CANCELLED");
    expect(await refusal(cancelDocument(db(), doc.id))).toEqual([409, "DOCUMENT_NOT_OPEN"]);
    expect(await refusal(cancelDocument(db(), NOBODY))).toEqual([404, "DOCUMENT_NOT_FOUND"]);
  });
});
