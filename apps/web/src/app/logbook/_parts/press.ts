// A barrier button pressed by hand (edge api/barrier.py _record), in the logbook's words.

/** The logbook's translator: a key under "logbook" and its values. */
export type Say = (key: string, values?: Record<string, string>) => string;

const SOURCES = ["EMERGENCY", "PERANGKAT"] as const;
const ACTIONS = ["open", "close", "end_hold"] as const;
const WHY = ["LOOP_OCCUPIED", "LOOP_UNREADABLE", "PORTAL_BUSY", "FAULT"] as const;

// a value this build does not know (a newer edge) gets a plain word, never the raw code
const known = (value: unknown, list: readonly string[]): string =>
  typeof value === "string" && list.includes(value) ? value : "other";

/** "Palang Darurat: naik oleh Budi", or "Palang Darurat: turun ditolak, masih ada kendaraan". */
export function pressText(
  say: Say,
  p: Record<string, unknown>,
  staff: string | null = null,
): string {
  const source = say(`press.source.${known(p.source, SOURCES)}`);
  const action = say(`press.action.${known(p.action, ACTIONS)}`);
  let text =
    p.result === "done"
      ? say("press.done", { source, action })
      : say("press.refused", { source, action, why: say(`press.why.${known(p.result, WHY)}`) });
  // a press saved before Palang Darurat dropped its reason (2026-12-22) still shows it
  if (typeof p.reason === "string" && p.reason !== "")
    text = say("press.withReason", { text, reason: p.reason });
  return staff ? say("press.by", { text, staff }) : text;
}

/** A BARRIER row a person pressed (it names its source), not the gate's own open or close of a pass. */
export const isPress = (p: Record<string, unknown>): boolean => typeof p.source === "string";
