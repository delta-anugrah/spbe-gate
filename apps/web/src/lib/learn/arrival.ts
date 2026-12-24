/** Whether a real truck has come to the gate while someone practises. */

import type { LaneState } from "../api";

/** The lanes seen empty so far, and whether one of them now holds a truck; a lane busy from the start counts only after it was empty. */
export function arrival(
  empty: ReadonlySet<string>,
  lanes: readonly { lane: string; state: LaneState }[],
): { empty: Set<string>; came: boolean } {
  const came = lanes.some((l) => l.state !== "IDLE" && empty.has(l.lane));
  const next = new Set(empty);
  for (const l of lanes) if (l.state === "IDLE") next.add(l.lane);
  return { empty: next, came };
}
