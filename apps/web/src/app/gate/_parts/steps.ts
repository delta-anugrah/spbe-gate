import type { Lane, LaneState } from "@/lib/api";

// the edge's lane_in.FACE_HOLDS: the only holds it checks the face again for
const RETRY_FACE_HOLDS = ["FACE_MISMATCH", "FACE_TIMEOUT", "LIVENESS_FAIL", "NO_ENROLLED_CREW"];
// LICENSE_EXPIRED stops at the face step too, but the face matched: only the licence is wrong
const FACE_HOLDS = [...RETRY_FACE_HOLDS, "LICENSE_EXPIRED"];
export const IDENTITY_HOLDS = [
  "VEHICLE_UNKNOWN",
  "VEHICLE_BLOCKED",
  "RFID_MISSING",
  "PLATE_RFID_MISMATCH",
];
export const VISIT_HOLDS = ["NO_OPEN_VISIT", "UNLOADING_INCOMPLETE", "QC_MISSING"]; // recorded later: check again
const EXIT_HOLDS = ["UNLOADING_INCOMPLETE", "QC_MISSING", "QTY_MISMATCH"];
const DOC_HOLDS = ["DOC_NOT_FOUND", "KIR_EXPIRED"];
// lane IN: the face on screen from arrival to the checklist (the check takes ~1 s; APD is looked at too)
const FACE_SHOWN: LaneState[] = ["IDENTIFYING", "DOC_CHECK", "FACE_CHECK", "CHECKLIST", "HOLD"];

const STEPS_IN: LaneState[] = ["IDENTIFYING", "DOC_CHECK", "FACE_CHECK", "CHECKLIST", "PASSING"];
const STEPS_OUT: LaneState[] = ["IDENTIFYING", "VISIT_CHECK", "EXIT_CHECK", "PASSING"];

export function stepsOf(lane: Pick<Lane, "direction">): LaneState[] {
  return lane.direction === "OUT" ? STEPS_OUT : STEPS_IN;
}

/** The step a HOLD stopped at. */
function holdStep(hold: string): LaneState {
  if (DOC_HOLDS.includes(hold)) return "DOC_CHECK";
  if (hold === "NO_OPEN_VISIT") return "VISIT_CHECK";
  if (EXIT_HOLDS.includes(hold)) return "EXIT_CHECK";
  if (FACE_HOLDS.includes(hold)) return "FACE_CHECK";
  if (hold === "CHECKLIST_TIMEOUT") return "CHECKLIST";
  return "IDENTIFYING";
}

/** The index of the lit step: OPENING shows as the barrier step, a HOLD as the step it stopped at, IDLE and REJECTED as none (-1). */
export function stepOf(lane: Pick<Lane, "direction" | "state" | "hold">): number {
  let at: LaneState = lane.state;
  if (lane.state === "OPENING") at = "PASSING";
  if (lane.state === "HOLD") at = holdStep(lane.hold ?? "");
  return stepsOf(lane).indexOf(at);
}

export const canRetryFace = (hold: string): boolean => RETRY_FACE_HOLDS.includes(hold);

/** The face check's outcome, flashed over the camera: none while it runs or before it ran. */
export function faceResult(lane: Pick<Lane, "state" | "face" | "crew">): "ok" | "bad" | null {
  if (lane.state === "FACE_CHECK" || !lane.face) return null;
  return lane.crew ? "ok" : "bad";
}

export const faceShown = (lane: Pick<Lane, "direction" | "state">): boolean =>
  lane.direction === "IN" && FACE_SHOWN.includes(lane.state);

export const identifying = (lane: Pick<Lane, "state" | "hold">): boolean =>
  lane.state === "IDENTIFYING" ||
  (lane.state === "HOLD" && IDENTITY_HOLDS.includes(lane.hold ?? ""));
