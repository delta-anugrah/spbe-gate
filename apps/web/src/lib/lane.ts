/** A gate lane as the edge reports it (SPEC-EDGE §4.4): GET /api/lanes/{lane} and every tablet action answer it. */

import type { LaneRetry } from "./lane-retry";
import type { LaneSop } from "./sop";
import type { LaneVoice } from "./voice-player";

export type LaneState =
  | "IDLE"
  | "IDENTIFYING"
  | "DOC_CHECK"
  | "FACE_CHECK"
  | "CHECKLIST"
  | "OPENING"
  | "PASSING"
  | "HOLD"
  | "REJECTED"
  | "VISIT_CHECK" // lane OUT: looking for the vehicle's visit inside
  | "EXIT_CHECK"; // lane OUT: waiting for the amount (cylinders / kg)

export type LaneInfo = { id: string; direction: string; purpose: string; face_required: boolean };

export type Lane = LaneVoice & {
  lane: string;
  direction: "IN" | "OUT";
  state: LaneState;
  since: string | null;
  attempt_id: string | null;
  flow: "RECEIVING" | "DISPATCH" | null;
  vehicle: { id: string; plate: string; type: string } | null;
  rfid_epc: string | null;
  plate: string | null; // read by the ANPR or typed
  document: { type: string; number: string; qty: number; uom: string } | null;
  crew: { code: string; name: string } | null;
  face: { reason: string; score: number; live: number } | null;
  hold: string | null;
  can_allow: boolean;
  flags: string[];
  barrier: "open" | "closed"; // simulated until the IO driver
  visit_id: string | null; // lane OUT: the visit found for the vehicle
  inside: { visit_id: string; plate: string; gate_in_at: string } | null; // lane IN: a tag of a truck still inside
  loop_sensor: boolean; // an IO module's loop ends the pass; without it the tablet's Selesai does
  waiting: { epc: string | null; plate: string | null; since: string } | null; // idle: a vehicle here waits while the other direction uses the shared barriers
  loop_missed: boolean; // barrier open a while and no vehicle has reached the loop
} & LaneSop & // the optional checks this pass runs (a step left out is not shown) and the SOP checklist
  LaneRetry; // the retries by the cameras the edge takes now
