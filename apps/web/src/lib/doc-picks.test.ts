import { describe, expect, it } from "vitest";

import { docPicks } from "./doc-picks";
import type { Document } from "./documents";

const NOW = new Date("2026-12-23T03:00:00Z");
function doc(p: Partial<Document>): Document {
  return {
    ...{ id: "x", type: "LO", number: "LO-1", company_code: "KOP", company_name: "Kopana Bandung" },
    created_at: "2026-12-23T03:00:00Z",
    ...{
      vehicle_plate: null,
      vehicle_type: null,
      qty: 1,
      uom: "CYL",
      product: "LPG 3 kg",
      status: "OPEN",
      source: "CLOUD",
    },
    ...{
      valid_from: "2026-12-22T00:00:00Z",
      valid_to: "2026-12-25T00:00:00Z",
      created_by_name: null,
    },
    ...{
      reason: null,
      cloud_checked: true,
      conflict: false,
      edited_by_name: null,
      edit_reason: null,
    },
    ...{ edited_at: null, gate_edited: false },
    ...p,
  };
}
const ids = (d: Document[]) => d.map((x) => x.id);

describe("the SPA/LO numbers to tap", () => {
  const docs = [
    doc({ id: "lo-kop", number: "LO/2026/001" }),
    doc({ id: "lo-late", number: "LO/2026/002", valid_to: "2026-12-24T00:00:00Z" }),
    doc({ id: "lo-other", company_code: "JAL", company_name: "PT Jaya Abadi Lestari" }),
    doc({ id: "spa-mine", type: "SPA", vehicle_plate: "D 8783 FW", company_code: "JAL" }),
    doc({ id: "spa-other", type: "SPA", vehicle_plate: "D 9585 AJ", company_code: "JAL" }),
    doc({ id: "used", status: "IN_USE" }),
    doc({ id: "expired", valid_to: "2026-12-23T02:00:00Z" }),
    doc({ id: "later", valid_from: "2026-12-24T00:00:00Z" }),
  ];

  it("offers every open, valid one of the type when the truck is unknown, soonest to expire first", () => {
    expect(ids(docPicks(docs, { type: "LO", typed: "", truck: null, now: NOW }))).toEqual([
      "lo-late",
      "lo-kop",
      "lo-other",
    ]);
  });

  it("offers a known truck only its company's documents without a plate", () => {
    expect(
      ids(
        docPicks(docs, {
          type: "LO",
          typed: "",
          truck: { plate: "D 1 X", companyCode: "KOP" },
          now: NOW,
        }),
      ),
    ).toEqual(["lo-late", "lo-kop"]);
  });

  it("offers a skid tank the SPA naming its plate, spaces and case ignored", () => {
    const truck = { plate: "d8783fw", companyCode: "JAL" };
    expect(ids(docPicks(docs, { type: "SPA", typed: "", truck: truck, now: NOW }))).toEqual([
      "spa-mine",
    ]);
  });

  it("offers a skid tank its own LO beside its SPA while no type is picked", () => {
    const own = doc({ id: "lo-mine", vehicle_plate: "D 8783 FW", company_code: "JAL" });
    const other = doc({ id: "do", type: "DO", vehicle_plate: "D 8783 FW", company_code: "JAL" });
    const truck = { plate: "D 8783 FW", companyCode: "TRP" };
    const picks = docPicks([...docs, own, other], { type: null, typed: "", truck, now: NOW });
    expect(ids(picks)).toEqual(["spa-mine", "lo-mine"]);
  });

  it("narrows to what is typed: part of the number, the company or the plate", () => {
    expect(ids(docPicks(docs, { type: "LO", typed: "001", truck: null, now: NOW }))).toEqual([
      "lo-kop",
    ]);
    expect(ids(docPicks(docs, { type: "LO", typed: "jaya abadi", truck: null, now: NOW }))).toEqual(
      ["lo-other"],
    );
    expect(ids(docPicks(docs, { type: "SPA", typed: "9585", truck: null, now: NOW }))).toEqual([
      "spa-other",
    ]);
  });
});
