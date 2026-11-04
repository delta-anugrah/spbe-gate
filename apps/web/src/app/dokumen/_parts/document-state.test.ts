import { describe, expect, it } from "vitest";

import { docState } from "./document-state";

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
