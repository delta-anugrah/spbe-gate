import type { Lane, LaneState } from "@/lib/api";
import { failHint } from "../../../lib/face-guide";
import { shownFlags } from "../../../lib/flags";

// the edge's lane_in.FACE_HOLDS, CREW_SUBSTITUTE and LICENSE_EXPIRED: the holds at the face step
const FACE_HOLDS = [
  "FACE_MISMATCH",
  "FACE_TIMEOUT",
  "LIVENESS_FAIL",
  "NO_ENROLLED_CREW",
  "CREW_SUBSTITUTE",
  "LICENSE_EXPIRED",
];
const BARRED_HOLDS = ["VEHICLE_BLOCKED", "COMPANY_INACTIVE"]; // known, and never let in
export const IDENTITY_HOLDS = [
  "VEHICLE_UNKNOWN",
  ...BARRED_HOLDS,
  "RFID_MISSING",
  "PLATE_RFID_MISMATCH",
  "TAG_CHOICE",
];
export const VISIT_HOLDS = ["NO_OPEN_VISIT", "UNLOADING_INCOMPLETE", "QC_MISSING"]; // recorded later: check again
const EXIT_HOLDS = ["UNLOADING_INCOMPLETE", "QC_MISSING", "QTY_MISMATCH"];
// the edge's DocRef problems, in its order: the number typed did not fit (lane_in), so it may be typed again
export const DOC_HOLDS = [
  "DOC_NOT_FOUND",
  "DOC_CONFLICT",
  "DOC_CANCELLED",
  "DOC_USED",
  "DOC_NOT_YET",
  "DOC_EXPIRED",
  "DOC_WRONG_TYPE",
  "DOC_WRONG_VEHICLE",
  "DOC_WRONG_COMPANY",
];
const DOC_STEP_HOLDS = [...DOC_HOLDS, "KIR_EXPIRED"];
// lane IN: the face on screen from arrival to the checklist (the check takes ~1 s; APD is looked at too)
const FACE_SHOWN: LaneState[] = ["IDENTIFYING", "DOC_CHECK", "FACE_CHECK", "CHECKLIST", "HOLD"];

// three steps the tablet shows (Abel 2026-12-08): the checklist is part of the gate step, the gate keeper's last look before the barrier
const STEPS_IN: LaneState[] = ["IDENTIFYING", "DOC_CHECK", "FACE_CHECK", "PASSING"];
const STEPS_OUT: LaneState[] = ["IDENTIFYING", "VISIT_CHECK", "EXIT_CHECK", "PASSING"];

type Checks = Pick<Lane, "direction" | "doc_check" | "exit_check">;

/** The lane's steps, without the optional checks this pass leaves out. */
export function stepsOf(lane: Checks): LaneState[] {
  if (lane.direction === "OUT")
    return STEPS_OUT.filter((s) => lane.exit_check || s !== "EXIT_CHECK");
  return STEPS_IN.filter((s) => lane.doc_check || s !== "DOC_CHECK");
}

/** The step a HOLD stopped at. */
function holdStep(hold: string): LaneState {
  if (DOC_STEP_HOLDS.includes(hold)) return "DOC_CHECK";
  if (hold === "NO_OPEN_VISIT") return "VISIT_CHECK";
  if (EXIT_HOLDS.includes(hold)) return "EXIT_CHECK";
  if (FACE_HOLDS.includes(hold)) return "FACE_CHECK";
  if (hold === "CHECKLIST_TIMEOUT") return "PASSING";
  return "IDENTIFYING";
}

/** The index of the lit step: OPENING shows as the barrier step, a HOLD as the step it stopped at, IDLE and REJECTED as none (-1). */
export function stepOf(lane: Checks & Pick<Lane, "state" | "hold">): number {
  let at: LaneState = lane.state;
  if (lane.state === "OPENING" || lane.state === "CHECKLIST") at = "PASSING";
  if (lane.state === "HOLD") at = holdStep(lane.hold ?? "");
  if (at === "DOC_CHECK" && !lane.doc_check) at = "IDENTIFYING"; // the KIR (kir_check) is checked there
  return stepsOf(lane).indexOf(at);
}

export type Tone = "done" | "now" | "stop" | "todo";

type ToneLane = Checks & Pick<Lane, "state" | "hold" | "crew" | "flags">;

/** A step passed with its check failed (warn mode or the gate keeper's allow): stays red, never a green tick. */
function passedFailing(lane: ToneLane, step: LaneState | undefined): boolean {
  if (step === "FACE_CHECK") return lane.crew === null; // no matched crew
  if (step === "DOC_CHECK") return lane.flags.some((f) => DOC_HOLDS.includes(f)); // no document linked
  return false;
}

/** How step k looks: done before the lit one (the lit gate step too once the barrier is up), red at a HOLD. */
export function toneOf(lane: ToneLane, k: number): Tone {
  const step = stepOf(lane);
  const opened = lane.state === "OPENING" || lane.state === "PASSING";
  if (k < step || (opened && k === step))
    return passedFailing(lane, stepsOf(lane)[k]) ? "stop" : "done";
  if (k === step) return lane.state === "HOLD" ? "stop" : "now";
  return "todo";
}

/** The face check's outcome, flashed over the camera: none while it runs or before it ran. */
export function faceResult(lane: Pick<Lane, "state" | "face" | "crew">): "ok" | "bad" | null {
  if (lane.state === "FACE_CHECK" || !lane.face) return null;
  return lane.crew ? "ok" : "bad";
}

/** The hint under a HOLD's text: only at a face hold the face check caused. */
export const holdHint = (lane: Pick<Lane, "face" | "crew">, hold: string): string | null =>
  FACE_HOLDS.includes(hold) ? failHint(lane.face?.hint, lane.crew !== null) : null;

export const faceShown = (lane: Pick<Lane, "direction" | "state">): boolean =>
  lane.direction === "IN" && FACE_SHOWN.includes(lane.state);

export const identifying = (lane: Pick<Lane, "state" | "hold">): boolean =>
  lane.state === "IDENTIFYING" ||
  (lane.state === "HOLD" && IDENTITY_HOLDS.includes(lane.hold ?? ""));

/** The plate camera shows live by itself: the gate keeper must look at the truck (held on who it is). Otherwise a button opens it. */
export const cameraNeeded = (lane: Pick<Lane, "state" | "hold">): boolean =>
  lane.state === "HOLD" && !BARRED_HOLDS.includes(lane.hold ?? "") && identifying(lane);

/** The lane waits for the SPA/LO number: at DOC_CHECK, or held on a document code (typed again), as the edge's awaiting_number(). */
export const awaitingNumber = (lane: Pick<Lane, "state" | "hold" | "doc_check">): boolean =>
  lane.doc_check &&
  (lane.state === "DOC_CHECK" || (lane.state === "HOLD" && DOC_HOLDS.includes(lane.hold ?? "")));

// flags that note something without a check having failed
const INFO_FLAGS = ["OVERRIDE"];

/** The checks this pass failed and was let through anyway (warn mode, or the gate keeper's allow): asked about before the barrier opens. */
export const failedChecks = (lane: Pick<Lane, "flags">): string[] =>
  shownFlags(lane.flags).filter((f) => !INFO_FLAGS.includes(f));

/** A pass that opens the barrier despite failed checks needs the gate keeper's note; the edge refuses it without one (NOTES_REQUIRED). */
export const notesMissing = (lane: Pick<Lane, "flags">, opens: boolean, notes: string): boolean =>
  opens && failedChecks(lane).length > 0 && notes.trim() === "";

/** Whether this change of the APD box tells the edge, so "APD lengkap" is heard at once: a tick at the checklist, never an untick (Abel 2026-12-17). */
export const apdTickSent = (state: string, was: boolean, on: boolean): boolean =>
  on && !was && state === "CHECKLIST";

/** The lane's colour class: IN green, OUT red (its tab and its panel). */
export const dirClass = (direction: string): string => (direction === "OUT" ? "dir-out" : "dir-in");

/** The tag's vehicle plate while the camera read none, for display only: checks and evidence still see no plate. */
export const unreadTagPlate = (
  lane: Pick<Lane, "plate" | "rfid_epc" | "vehicle">,
): string | null =>
  lane.plate === null && lane.rfid_epc !== null ? (lane.vehicle?.plate ?? null) : null;

/** Whether this pass needs the plate camera: lane IN unless the tag gives the plate (Abel 2026-12-30), lane OUT only with "Cek plat di gate keluar" on. */
export const platePass = (
  lane: Pick<Lane, "direction" | "exit_plate_check" | "plate_by_tag">,
): boolean => (lane.direction === "IN" ? !lane.plate_by_tag : lane.exit_plate_check);

/** "Lihat kamera" is offered only while this pass still waits for a plate, the camera's or the tag's (Abel 2026-12-28). */
export const cameraOffered = (
  lane: Pick<
    Lane,
    "direction" | "exit_plate_check" | "plate_by_tag" | "plate" | "rfid_epc" | "vehicle"
  >,
): boolean => platePass(lane) && lane.plate === null && unreadTagPlate(lane) === null;
