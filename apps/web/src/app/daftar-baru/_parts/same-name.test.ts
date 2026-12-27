import { describe, expect, it } from "vitest";

import type { Crew } from "@/lib/api";

import { sameName } from "./same-name";

const crew = (name: string, company_code: string): Crew => ({
  id: `${company_code}-${name}`,
  code: "DRV-001",
  name,
  role: "DRIVER",
  company_code,
  company_name: company_code,
  consent: true,
  templates: 5,
  created_at: "2026-12-01T02:00:00Z",
});

const CREWS = [crew("Budi Santoso", "AGT-001"), crew("Budi Santoso", "AGT-002")];

describe("sameName", () => {
  it("finds a crew of the same company whatever the case and spaces", () => {
    expect(sameName(CREWS, "AGT-001", "  budi   SANTOSO ")).toEqual([CREWS[0]]);
  });

  it("ignores the same name at another company, another name and a blank one", () => {
    expect(sameName(CREWS, "AGT-003", "Budi Santoso")).toEqual([]);
    expect(sameName(CREWS, "AGT-001", "Budi")).toEqual([]);
    expect(sameName(CREWS, "AGT-001", "  ")).toEqual([]);
  });
});
