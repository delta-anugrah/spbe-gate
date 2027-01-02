/** What the edge tells the gate keeper beside the lane's state: the camera retries it takes now, and what an idle lane says about a tag it did not take (docs/SPEC-EDGE.md §3.3, §4.4). */

import type { LaneModeState } from "./lane-mode";
import type { LaneRetry } from "./lane-retry";

/** HOLD TAG_CHOICE: a registered truck whose tag was read, for the gate keeper to pick. */
export type TagChoice = { vehicle_id: string; plate: string; type: string; strength: number };

/** An idle lane's tag of a truck that just passed: taken again in left_s seconds. */
export type TagRest = { plate: string | null; left_s: number };

// LaneModeState: Otomatis / Manual and the open "Mulai scan" window
export type LaneHints = LaneRetry &
  LaneModeState & {
    inside: { visit_id: string; plate: string; gate_in_at: string } | null; // lane IN: a tag of a truck still inside
    to_exit?: "possible" | "likely" | null; // lane IN: its truck can be moved to lane OUT; likely: the OUT antenna read it first
    portal_busy?: boolean; // a tag read while the gate's other lane still has its truck
    unknown_tag?: string | null; // idle: an unregistered tag's EPC, which starts nothing
    tag_rest?: TagRest | null;
    loop_lost?: boolean; // the loop sensor cannot be read, or was lost during this pass: Selesai ends it
    loop_short?: boolean; // the loop was occupied too briefly for a truck: Selesai ends the pass if it was one
    barrier_up?: boolean; // not known to be down, and no pass has it raised: Turun lowers it
    tag_choices?: TagChoice[]; // HOLD TAG_CHOICE, strongest tag first
    tailgate?: string | null; // the plate of a truck that may have followed this one through
  };

/** A face check's hint: why most frames did not count (TOO_SMALL, YAW, DARK, BRIGHT, BLUR, NO_FACE); absent from an older edge. */
export type FaceHint = { hint?: string | null };

type Passing = { state: string; loop_sensor: boolean; loop_lost?: boolean; loop_short?: boolean };

/** The barrier is open and its loop cannot be read, or was lost during the pass: nothing but the gate keeper's Selesai ends the pass. */
export const loopLostPass = (lane: Passing): boolean =>
  lane.state === "PASSING" && lane.loop_lost === true;

/** Something crossed the loop under the raised barrier too quickly for a truck: the pass stays open. */
export const loopShortPass = (lane: Passing): boolean =>
  lane.state === "PASSING" && lane.loop_short === true;

/** Whether Selesai shows: no loop, one that cannot be read, or one occupied too briefly. */
export const canFinish = (lane: Passing): boolean =>
  loopLostPass(lane) || loopShortPass(lane) || (lane.state === "PASSING" && !lane.loop_sensor);
