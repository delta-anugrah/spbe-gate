import "server-only";

import type { Pool } from "pg";
import { z } from "zod";

import { AUDIO_OUTPUTS, type AudioOutput } from "../lib/audio-output";
import { inTx, type Queryable } from "./db";
import { audit } from "./roles";

export const outputIn = z.object({ output: z.enum(AUDIO_OUTPUTS) });

/** audio_output (edge migration 0015), one row; no row or an unknown value plays on the tablet. */
export async function audioOutput(q: Queryable): Promise<{ output: AudioOutput }> {
  const rows = (await q.query<{ output: string }>("SELECT output FROM audio_output")).rows;
  return { output: outputIn.shape.output.catch("tablet").parse(rows[0]?.output) };
}

/** Saves where the clips play and audits a change; the edge reads it at each vehicle's arrival. */
export async function saveAudioOutput(pool: Pool, by: string, output: AudioOutput): Promise<void> {
  await inTx(pool, async (tx) => {
    if ((await audioOutput(tx)).output === output) return;
    const sql = `INSERT INTO audio_output (id, output, updated_at, updated_by)
                 VALUES (1, $1, now(), $2)
                 ON CONFLICT (id) DO UPDATE
                 SET output = EXCLUDED.output, updated_at = now(), updated_by = EXCLUDED.updated_by`;
    await tx.query(sql, [output, by]);
    await audit(tx, by, "AUDIO_OUTPUT", { output });
  });
}
