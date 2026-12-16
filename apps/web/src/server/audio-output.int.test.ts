import { afterAll, describe, expect, it } from "vitest";

import { audioOutput, saveAudioOutput } from "./audio-output";
import { db } from "./db";
import { newStaff } from "./testing";

afterAll(() => db().end());

const audits = async (by: string): Promise<object[]> => {
  const sql =
    "SELECT detail FROM audit_akses WHERE \"by\" = $1 AND action = 'AUDIO_OUTPUT' ORDER BY at";
  return (await db().query<{ detail: object }>(sql, [by])).rows.map((row) => row.detail);
};

describe("Keluaran suara (audio_output)", () => {
  it("plays on the tablet with no row", async () => {
    await db().query("DELETE FROM audio_output");
    expect(await audioOutput(db())).toEqual({ output: "tablet" });
  });

  it("saves, stamps who saved, audits only a change, and reads it back", async () => {
    const dev = await newStaff("DEVELOPER", "246810");
    await saveAudioOutput(db(), dev.id, "tablet");
    const before = (await audits(dev.id)).length;

    await saveAudioOutput(db(), dev.id, "both");
    await saveAudioOutput(db(), dev.id, "both"); // no change, no audit
    expect(await audioOutput(db())).toEqual({ output: "both" });
    const by = await db().query("SELECT updated_by FROM audio_output");
    expect(by.rows).toEqual([{ updated_by: dev.id }]);

    await saveAudioOutput(db(), dev.id, "gate");
    expect((await audits(dev.id)).slice(before)).toEqual([{ output: "both" }, { output: "gate" }]);
    await saveAudioOutput(db(), dev.id, "tablet");
  });
});
