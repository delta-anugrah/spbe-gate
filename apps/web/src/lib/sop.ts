/** SOP-OPS-002 on the tablet (docs/FLOW-GATE.md, Alur SOP): the lane's checklist and the calls each role makes with its own code and PIN. */

import type { Lane } from "./api";
import { call, send } from "./call";
import type { SopSwitch } from "./gate-settings";
import type { PcContext } from "./pc";

export type StepMark = "ok" | "manual" | "wait" | "fail" | "override";

/** A checklist row as the edge sends it: by is "CODE Nama" of who typed, recorded or allowed it. */
export type SopStep = { key: string; mark: StepMark; by: string | null };

export type LaneSop = Omit<PcContext["switches"], "live_gate" | SopSwitch> & {
  sop: boolean; // a SOP switch is on: the tablet shows the checklist
  manager_hold: boolean; // only the Manager SPBE answers a HOLD, with its PIN
  facility_ready: boolean;
  checklist: SopStep[];
};

/** Who acts now: its own code and PIN, whoever is signed in on the tablet. */
export type Actor = { code: string; pin: string };

export type BastInput = {
  number: string;
  finished_at: string; // ISO-8601 with its offset
  kg: string; // "8000.5": at most 3 decimals
  photo_jpeg?: string; // data:image/jpeg;base64,...
  signers?: string; // the manual form: who signed
  reason?: string; // the manual form: why no scan
};

export type GiResult = { gi_number: string | null; state: "POSTED" | "QUEUED" };

const v = (id: string) => `/sop/visits/${encodeURIComponent(id)}`;

export const sop = {
  decide: (lane: string, body: Actor & { action: "allow" | "reject"; reason: string }) =>
    call<Lane>(`/sop/lanes/${encodeURIComponent(lane)}/decide`, send("POST", body)),
  facility: () => call<{ ready: boolean }>("/sop/facility"),
  setFacility: (body: Actor & { ready: boolean }) =>
    call<{ ready: boolean }>("/sop/facility", send("POST", body)),
  bast: (visit: string, body: Actor & BastInput) =>
    call<void>(`${v(visit)}/bast`, send("POST", body)),
  verify: (visit: string, body: Actor) => call<void>(`${v(visit)}/verify`, send("POST", body)),
  gi: (visit: string) => call<GiResult>(`${v(visit)}/gi`, { method: "POST" }),
  refresh: (lane: string) =>
    call<Lane>(`/lanes/${encodeURIComponent(lane)}/refresh`, { method: "POST" }),
  receipt: (visit: string) => call<{ lines: string[] }>(`/receipts/${encodeURIComponent(visit)}`),
  print: (visit: string) =>
    call<unknown>(`/receipts/${encodeURIComponent(visit)}/print`, { method: "POST" }),
  setExtraRoles: (staff: string, roles: string[]) =>
    call<void>(`/staff/${encodeURIComponent(staff)}/extra-roles`, send("PUT", { roles })),
};
