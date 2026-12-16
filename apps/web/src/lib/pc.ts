/** Typed calls to /api/pc: this PC's location agent (agen-lokasi). Kept out of api.ts, which is at its size limit. */

import { call, send } from "./call";
import type { GateSwitches } from "./gate-settings";

/** What the shell reads of this PC with the signed-in staff: the gate switches and its SPBE, null before activation. */
export type PcContext = {
  switches: GateSwitches;
  site: { code: string; name: string; timezone: string } | null;
};

/** The agent's identity once activated, and how it is doing. Times are UTC ISO-8601. */
export type PcStatus = {
  activated: boolean;
  name: string | null; // PL-00012
  kind: string | null;
  server: string;
  certificateExpiresAt: string | null;
  lastReportAt: string | null;
  queueSize: number; // events waiting to be sent
  alarms: string[];
};

export type PcActivated = { name: string; certificateExpiresAt: string };

export const pc = {
  status: () => call<PcStatus>("/pc/status"),
  activate: (code: string) => call<PcActivated>("/pc/activation", send("POST", { code })),
};
