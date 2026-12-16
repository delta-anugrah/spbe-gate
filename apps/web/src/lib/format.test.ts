import { describe, expect, it } from "vitest";

import { amountText } from "./format";

describe("amountText", () => {
  it("shows a document's quantity with its unit", () => {
    expect(amountText(15000, "kg", "Tanpa jumlah")).toBe("15.000 kg");
  });

  it("shows a document without a quantity (qty 0) as such, never 0 tabung", () => {
    expect(amountText(0, "tabung", "Tanpa jumlah")).toBe("Tanpa jumlah");
  });
});
