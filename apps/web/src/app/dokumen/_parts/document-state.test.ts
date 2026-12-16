import { describe, expect, it } from "vitest";

import { docOffers, docState, historyValue } from "./document-state";

const VALID = { valid_from: "2026-11-01T00:00:00+07:00", valid_to: "2026-11-30T23:59:59+07:00" };
const at = (iso: string): number => Date.parse(iso);

describe("docState", () => {
  it("an open document is active within its days, WIB", () => {
    expect(docState({ status: "OPEN", ...VALID }, at("2026-11-04T09:00:00+07:00"))).toBe("ACTIVE");
    expect(docState({ status: "OPEN", ...VALID }, at("2026-10-31T23:59:00+07:00"))).toBe("NOT_YET");
    expect(docState({ status: "OPEN", ...VALID }, at("2026-12-01T00:00:01+07:00"))).toBe("EXPIRED");
  });

  it("a used, finished or cancelled document says so whatever the date", () => {
    const now = at("2026-11-04T09:00:00+07:00");
    expect(docState({ status: "IN_USE", ...VALID }, now)).toBe("IN_USE");
    expect(docState({ status: "CONSUMED", ...VALID }, now)).toBe("CONSUMED");
    expect(docState({ status: "CANCELLED", ...VALID }, now)).toBe("CANCELLED");
  });
});

describe("historyValue", () => {
  it("shows a quantity of 0 as no quantity, both ways", () => {
    expect(historyValue("Jumlah", "0", "Tanpa jumlah")).toBe("Tanpa jumlah");
    expect(historyValue("Jumlah", 0, "Tanpa jumlah")).toBe("Tanpa jumlah");
    expect(historyValue("Jumlah", "0.000", "Tanpa jumlah")).toBe("Tanpa jumlah");
  });

  it("keeps any other value as stored", () => {
    expect(historyValue("Jumlah", "560", "Tanpa jumlah")).toBe("560");
    expect(historyValue("Plat", "0", "Tanpa jumlah")).toBe("0");
    expect(historyValue("Jumlah", "", "Tanpa jumlah")).toBe("");
    expect(historyValue("Plat", null, "Tanpa jumlah")).toBe("-");
  });
});

describe("docOffers", () => {
  const all = { ubah: true, batal: true };
  it("an open gate document can be changed and cancelled", () => {
    expect(docOffers({ status: "OPEN", source: "GATE" }, all)).toEqual({
      edit: true,
      cancel: true,
    });
  });
  it("the cloud cancels its own: only Ubah on an open cloud document", () => {
    expect(docOffers({ status: "OPEN", source: "CLOUD" }, all)).toEqual({
      edit: true,
      cancel: false,
    });
  });
  it("nothing on a document no longer open, or without the role's actions", () => {
    expect(docOffers({ status: "IN_USE", source: "GATE" }, all)).toEqual({
      edit: false,
      cancel: false,
    });
    const none = { ubah: false, batal: false };
    expect(docOffers({ status: "OPEN", source: "GATE" }, none)).toEqual({
      edit: false,
      cancel: false,
    });
  });
});
