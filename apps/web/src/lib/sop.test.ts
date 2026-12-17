import { describe, expect, it } from "vitest";

import { type Holder, matching } from "./sop";

const ALL: Holder[] = [
  { code: "SPV-001", name: "Siti Rahma", role: "SITE_SUPERVISOR" },
  { code: "GK-007", name: "Budi Santoso", role: "SITE_SUPERVISOR" },
];

describe("the code picker's search", () => {
  it("finds by name or code in any case, and shows all for an empty search", () => {
    expect(matching(ALL, "")).toEqual(ALL);
    expect(matching(ALL, "  ")).toEqual(ALL);
    expect(matching(ALL, "siti").map((h) => h.code)).toEqual(["SPV-001"]);
    expect(matching(ALL, "gk-0").map((h) => h.code)).toEqual(["GK-007"]);
    expect(matching(ALL, "zzz")).toEqual([]);
  });
});
