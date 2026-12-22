import type { LaneState } from "@/lib/api";

/** The lane the tablet moves to: another lane whose truck just arrived (IDLE before, not now), only
 * while the lane shown has no truck of its own (IDLE), so a gate keeper mid-check keeps the screen. */
export function laneToFollow(
  shown: LaneState | null,
  before: Record<string, LaneState>,
  now: Record<string, LaneState>,
): string | null {
  if (shown !== "IDLE") return null;
  for (const [id, state] of Object.entries(now)) {
    if (state !== "IDLE" && (before[id] ?? "IDLE") === "IDLE") return id;
  }
  return null;
}
