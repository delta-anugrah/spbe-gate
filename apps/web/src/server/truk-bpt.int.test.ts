import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { newStaff, testPlates, unique } from "./testing";
import { createVehicle } from "./vehicles";

afterAll(() => db().end());

describe("a Truk BPT (OWNER) registered on the tablet", () => {
  it("takes a Truk BPT of any company, and records who registered it", async () => {
    const by = await newStaff("GATE_KEEPER", "135790");
    for (const company_code of ["TRP-001", "AGT-001"]) {
      const input = { plate: `T ${unique()}`, type: "OWNER" as const, company_code };
      const { type, plate } = await createVehicle(db(), input, testPlates, by.id);
      expect(type).toBe("OWNER");
      const sql =
        "SELECT \"by\" FROM audit_akses WHERE action = 'VEHICLE_CREATED' AND detail->>'plate' = $1 AND detail->>'type' = 'OWNER'";
      expect((await db().query(sql, [plate])).rows).toEqual([{ by: by.id }]);
    }
  });
});
