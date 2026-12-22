// Palang Darurat on the gate page: its reason and its second look before a lowering (design 2026-12-22).

import { EMERGENCY_REASON_MAX, type LoopView } from "./barrier";
import { isClearReason, UNSAFE } from "./reason-min";

export const EMERGENCY_REASONS = [
  "evacuation",
  "emergency_vehicle",
  "system_error",
  "other",
] as const;
export type EmergencyReason = (typeof EMERGENCY_REASONS)[number];

/** UNSAFE's characters as the warning lists them (a parameter: the message itself would read < as a tag). */
export const UNSAFE_CHARS = "< > \" ' & `";

/** Lainnya's typed text holds a character the edge refuses (422 UNSAFE_TEXT): said under the field before any press. */
export const unsafeReason = (typed: string): boolean => UNSAFE.test(typed);

/** The reason sent: a preset's own words, or the typed one for Lainnya; null while none is picked or the typed one is not clear or not safe. */
export function emergencyReason(
  pick: EmergencyReason | null,
  typed: string,
  label: (pick: EmergencyReason) => string,
): string | null {
  if (pick === null) return null;
  if (pick !== "other") return label(pick);
  const text = typed.trim();
  const fits = [...text].length <= EMERGENCY_REASON_MAX && !unsafeReason(text);
  return isClearReason(text) && fits ? text : null;
}

/** A lane of the portal has no loop detector wired (or the edge lists none): the edge cannot see a vehicle there, so a Turun asks twice and is sent with confirm_no_loop, as the edge's io.blind() asks. */
export const withoutLoop = (lanes: string[], loops: LoopView[]): boolean =>
  lanes.some((lane) => loops.find((l) => l.lane === lane)?.sensor !== true);
