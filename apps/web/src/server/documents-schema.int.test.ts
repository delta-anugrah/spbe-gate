import { describe, expect, it } from "vitest";

import { documentIn, editIn } from "./documents";

const LO = {
  type: "LO",
  number: "LO-1",
  company_code: "AGT-001",
  product: "LPG_3KG",
  valid_from: "2026-12-16T00:00:00+07:00",
  valid_to: "2026-12-17T00:00:00+07:00",
  reason: "LO kertas dari agen",
};

describe("a document's quantity", () => {
  it("may be 0, a document without one (tanpa jumlah), on create and edit", () => {
    expect(documentIn.safeParse({ ...LO, qty: 0 }).success).toBe(true);
    expect(editIn.safeParse({ qty: 0, reason: LO.reason }).success).toBe(true);
  });

  it("is never negative", () => {
    expect(documentIn.safeParse({ ...LO, qty: -1 }).success).toBe(false);
  });
});
