import type { LaneState } from "@/lib/api";

/** The states to compare the next poll with: the others' and the shown lane's own, so a lane just left is not taken for an arrival. */
export function seenStates(
  others: Record<string, LaneState>,
  laneId: string | null,
  shown: LaneState | null,
): Record<string, LaneState> {
  return laneId && shown ? { ...others, [laneId]: shown } : others;
}

/** The lane to move to: one whose truck just arrived (IDLE before, not now), only while the lane shown is IDLE. */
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
