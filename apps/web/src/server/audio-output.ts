import "server-only";

import type { Pool } from "pg";
import { z } from "zod";

import { AUDIO_OUTPUTS, type AudioSettings } from "../lib/audio-output";
import { DEFAULT_SPEED, VOICE_SPEEDS } from "../lib/voice-player";
import { inTx, type Queryable } from "./db";
import { audit } from "./roles";

const speedIn = z.literal(VOICE_SPEEDS);
export const outputIn = z.object({ output: z.enum(AUDIO_OUTPUTS), speed: speedIn });

/** audio_output (edge migrations 0015, 0023), one row; no row or an unknown value plays on the tablet at 85 %. */
export async function audioOutput(q: Queryable): Promise<AudioSettings> {
  const sql = "SELECT output, speed FROM audio_output";
  const row = (await q.query<{ output: string; speed: number }>(sql)).rows[0];
  return {
    output: outputIn.shape.output.catch("tablet").parse(row?.output),
    speed: speedIn.catch(DEFAULT_SPEED).parse(row?.speed),
  };
}

/** Saves where the clips play and how fast, and audits a change; the edge reads it at each vehicle's arrival. */
export async function saveAudioOutput(
  pool: Pool,
  by: string,
  settings: AudioSettings,
): Promise<void> {
  const { output, speed } = settings;
  await inTx(pool, async (tx) => {
    const now = await audioOutput(tx);
    if (now.output === output && now.speed === speed) return;
    const sql = `INSERT INTO audio_output (id, output, speed, updated_at, updated_by)
                 VALUES (1, $1, $2, now(), $3)
                 ON CONFLICT (id) DO UPDATE
                 SET output = EXCLUDED.output, speed = EXCLUDED.speed,
                     updated_at = now(), updated_by = EXCLUDED.updated_by`;
    await tx.query(sql, [output, speed, by]);
    await audit(tx, by, "AUDIO_OUTPUT", { output, speed });
  });
}
