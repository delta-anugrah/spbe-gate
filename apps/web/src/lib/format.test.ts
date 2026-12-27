import { describe, expect, it } from "vitest";

import { amountText, dayTimeOf } from "./format";

describe("amountText", () => {
  it("shows a document's quantity with its unit", () => {
    expect(amountText(15000, "kg", "Tanpa jumlah")).toBe("15.000 kg");
  });

  it("shows a document without a quantity (qty 0) as such, never 0 tabung", () => {
    expect(amountText(0, "tabung", "Tanpa jumlah")).toBe("Tanpa jumlah");
  });
});

it("shows when a record was made on the site's day, not UTC's", () => {
  expect(dayTimeOf("2026-12-26T18:05:00+00:00")).toBe("27\u00a0Des\u00a02026, 01.05");
});
