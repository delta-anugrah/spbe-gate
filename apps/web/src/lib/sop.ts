/** SOP-OPS-002 on the tablet (docs/FLOW-GATE.md, Alur SOP): the lane's checklist and the calls the signed-in gate keeper makes. */

import type { Lane } from "./api";
import { call, send } from "./call";
import type { SopSwitch } from "./gate-settings";
import type { PcContext } from "./pc";

export type StepMark = "ok" | "manual" | "wait" | "fail" | "override";

/** A checklist row as the edge sends it: by is "CODE Nama" of who typed, recorded or allowed it. */
export type SopStep = { key: string; mark: StepMark; by: string | null };

export type LaneSop = Omit<PcContext["switches"], "live_gate" | SopSwitch> & {
  sop: boolean; // a SOP switch is on: the tablet shows the checklist
  manager_hold: boolean; // off since migration 0022: the gate keeper answers a HOLD
  facility_ready: boolean;
  checklist: SopStep[];
};

export const BAST_PHOTOS_MAX = 10; // a BAST of several pages, each its own photo

export type BastInput = {
  number: string;
  finished_at: string; // ISO-8601 with its offset
  kg: string; // "8000.5": at most 3 decimals
  photos_jpeg: string[]; // data:image/jpeg;base64,... each, one per page; empty: the manual form
  signers?: string; // the manual form: who signed
  reason?: string; // the manual form: why no scan
};

export type GiResult = { gi_number: string | null; state: "POSTED" | "QUEUED" };

const v = (id: string) => `/sop/visits/${encodeURIComponent(id)}`;

export const sop = {
  facility: () => call<{ ready: boolean }>("/sop/facility"),
  setFacility: (body: { ready: boolean }) =>
    call<{ ready: boolean }>("/sop/facility", send("POST", body)),
  bast: (visit: string, body: BastInput) => call<void>(`${v(visit)}/handover`, send("POST", body)),
  verify: (visit: string) => call<void>(`${v(visit)}/verify`, { method: "POST" }),
  gi: (visit: string) => call<GiResult>(`${v(visit)}/goods-issue`, { method: "POST" }),
  refresh: (lane: string) =>
    call<Lane>(`/lanes/${encodeURIComponent(lane)}/refresh`, { method: "POST" }),
  receipt: (visit: string) => call<{ lines: string[] }>(`/receipts/${encodeURIComponent(visit)}`),
  print: (visit: string) =>
    call<unknown>(`/receipts/${encodeURIComponent(visit)}/print`, { method: "POST" }),
};
