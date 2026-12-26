import { afterAll, describe, expect, it } from "vitest";

import { db } from "./db";
import { gateSwitches, saveGateSwitches } from "./gate-settings";
import { disabledFeatures, pagesOff, savePagesOff } from "./page-settings";
import { newStaff, refusal } from "./testing";

afterAll(() => db().end());

const audits = async (by: string): Promise<object[]> => {
  const sql =
    "SELECT detail FROM audit_akses WHERE \"by\" = $1 AND action = 'PAGE_SETTINGS' ORDER BY at";
  return (await db().query<{ detail: object }>(sql, [by])).rows.map((row) => row.detail);
};

describe("Setelan Gate, Halaman (disabled_features)", () => {
  it("saves the pages switched off, audits what changed, and the proxy's set follows at once", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    await savePagesOff(db(), dev.id, { disabled: [] });
    expect((await disabledFeatures(db())).has("logbook")).toBe(false); // now cached
    const before = (await audits(dev.id)).length;

    await savePagesOff(db(), dev.id, { disabled: ["logbook", "skid-tank"] });
    expect(await pagesOff(db())).toEqual({ disabled: ["logbook", "skid-tank"] });
    expect((await disabledFeatures(db())).has("logbook")).toBe(true); // the save cleared the cache
    await savePagesOff(db(), dev.id, { disabled: ["skid-tank"] });
    await savePagesOff(db(), dev.id, { disabled: [] });

    expect((await audits(dev.id)).slice(before)).toEqual([
      { logbook: false, "skid-tank": false },
      { logbook: true },
      { "skid-tank": true },
    ]);
    expect(await pagesOff(db())).toEqual({ disabled: [] });
  });

  it("refuses an unknown page, a Developer page and one that follows its gate switch", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const save = (code: string) => refusal(savePagesOff(db(), dev.id, { disabled: [code] }));
    expect(await save("nope")).toEqual([422, "INVALID_INPUT"]);
    expect(await save("setelan-gate")).toEqual([403, "FEATURE_LOCKED"]);
    expect(await save("hak-akses")).toEqual([403, "FEATURE_LOCKED"]);
    expect(await save("dokumen")).toEqual([403, "FEATURE_LOCKED"]);
    expect(await save("uji-wajah")).toEqual([403, "FEATURE_LOCKED"]); // its page is "/", always open
    expect(await pagesOff(db())).toEqual({ disabled: [] });
  });

  it("counts a page off while its gate switch is off, and follows a switch saved at once", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    const before = await gateSwitches(db());
    await saveGateSwitches(db(), dev.id, { ...before, doc_check: false });
    expect((await disabledFeatures(db())).has("dokumen")).toBe(true);
    await saveGateSwitches(db(), dev.id, { ...before, doc_check: true });
    expect((await disabledFeatures(db())).has("dokumen")).toBe(false);
    // the other way round: the demo gate closes while the real one is on
    await saveGateSwitches(db(), dev.id, { ...before, live_gate: true });
    expect((await disabledFeatures(db())).has("gate")).toBe(true);
    await saveGateSwitches(db(), dev.id, { ...before, live_gate: false });
    expect((await disabledFeatures(db())).has("gate")).toBe(false);
    await saveGateSwitches(db(), dev.id, before);
  });
});
