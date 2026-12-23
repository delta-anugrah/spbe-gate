/** What the edge tells the gate keeper beside the lane's state: the camera retries it takes now, and what an idle lane says about a tag it did not take (docs/SPEC-EDGE.md §3.3, §4.4). */

import type { LaneModeState } from "./lane-mode";
import type { LaneRetry } from "./lane-retry";

// LaneModeState: Otomatis / Manual and the open "Mulai scan" window
export type LaneHints = LaneRetry &
  LaneModeState & {
    inside: { visit_id: string; plate: string; gate_in_at: string } | null; // lane IN: a tag of a truck still inside
    portal_busy?: boolean; // a tag read while the gate's other lane still has its truck
  };

/** A face check's hint: why most frames did not count (TOO_SMALL, YAW, DARK, BRIGHT, BLUR, NO_FACE); absent from an older edge. */
export type FaceHint = { hint?: string | null };
