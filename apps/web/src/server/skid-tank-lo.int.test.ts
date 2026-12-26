import { systemClock } from "@spbe-gate/core";
import { afterAll, expect, it } from "vitest";

import { db } from "./db";
import { editDocument } from "./document-edits";
import { createDocument } from "./documents";
import { newStaff, refusal, testPlates, unique } from "./testing";
import { createVehicle } from "./vehicles";

const DAY_MS = 86_400_000;

afterAll(() => db().end());

it("takes a skid tank's own LO, bulk LPG of its company", async () => {
  const add = (type: "SKID_TANK" | "AGENT_TRUCK", company_code: string) =>
    createVehicle(db(), { plate: `T ${unique()}`, type, company_code }, testPlates);
  const tank = (await add("SKID_TANK", "TRP-001")).plate;
  const truck = (await add("AGENT_TRUCK", "AGT-001")).plate;
  const hand = {
    staff: (await newStaff("GATE_KEEPER", "135790")).id,
    plates: testPlates,
    check: () => Promise.resolve({ online: false as const }),
  };
  const now = systemClock.now().getTime();
  const input = {
    type: "LO" as const,
    number: `LO-${unique()}`,
    vehicle_plate: tank,
    qty: 15000,
    product: "LPG_BULK" as const,
    valid_from: new Date(now - DAY_MS).toISOString(),
    valid_to: new Date(now + DAY_MS).toISOString(),
  };

  const doc = await createDocument(db(), input, hand);
  expect(doc).toMatchObject({ type: "LO", company_code: "TRP-001", vehicle_type: "SKID_TANK" });
  expect(doc).toMatchObject({ vehicle_plate: tank, uom: "KG" });
  const fewer = { qty: 14000, reason: "Jumlah salah ketik" };
  expect((await editDocument(db(), doc.id, fewer, hand)).qty).toBe(14000);
  // it never becomes an agent truck's: bulk LPG stays a skid tank's
  const moved = { vehicle_plate: truck, reason: "Pindah ke truk agen" };
  expect(await refusal(editDocument(db(), doc.id, moved, hand))).toEqual([422, "LO_NEEDS_AGENT"]);
});
