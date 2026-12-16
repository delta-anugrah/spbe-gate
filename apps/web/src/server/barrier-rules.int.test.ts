import { afterAll, describe, expect, it } from "vitest";

import { barrierRules, saveBarrierRules } from "./barrier-rules";
import { db } from "./db";
import { newStaff } from "./testing";

afterAll(() => db().end());

const audits = async (by: string): Promise<object[]> => {
  const sql =
    "SELECT detail FROM audit_akses WHERE \"by\" = $1 AND action = 'BARRIER_RULES' ORDER BY at";
  return (await db().query<{ detail: object }>(sql, [by])).rows.map((row) => row.detail);
};

describe("Palang per jenis kendaraan (barrier_rules)", () => {
  it("reads both barriers for a type with no row", async () => {
    await db().query("DELETE FROM barrier_rules");
    expect(await barrierRules(db())).toEqual({ SKID_TANK: "both", AGENT_TRUCK: "both" });
  });

  it("saves, stamps who saved, audits only what changed, and reads it back", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    await saveBarrierRules(db(), dev.id, { SKID_TANK: "both", AGENT_TRUCK: "both" });
    const before = (await audits(dev.id)).length;

    await saveBarrierRules(db(), dev.id, { SKID_TANK: "left", AGENT_TRUCK: "both" });
    await saveBarrierRules(db(), dev.id, { SKID_TANK: "left", AGENT_TRUCK: "both" }); // no change, no audit
    expect(await barrierRules(db())).toEqual({ SKID_TANK: "left", AGENT_TRUCK: "both" });
    const by = await db().query(
      "SELECT updated_by FROM barrier_rules WHERE vehicle_type = 'SKID_TANK'",
    );
    expect(by.rows[0]).toEqual({ updated_by: dev.id });

    await saveBarrierRules(db(), dev.id, { SKID_TANK: "both", AGENT_TRUCK: "right" });
    expect((await audits(dev.id)).slice(before)).toEqual([
      { SKID_TANK: "left" },
      { SKID_TANK: "both", AGENT_TRUCK: "right" },
    ]);
  });
});
