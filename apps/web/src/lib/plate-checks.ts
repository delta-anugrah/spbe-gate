// Perangkat's tab Cek Kamera Plat: what the plate camera read of each truck its tag named (edge gate_events ANPR).

import { call } from "./call";

export type PlateCheck = {
  id: string;
  attempt: string;
  ts: string;
  lane: string;
  tag: string; // the plate of the tag's vehicle
  camera: string | null; // null: the camera read none
  same: boolean | null;
  claude: boolean; // read by Claude, not by the PC
};

export type PlateResult = "same" | "different" | "missed";

export const plateChecks = (day: string) => call<PlateCheck[]>(`/plate-checks?day=${day}`);

export const resultOf = (c: Pick<PlateCheck, "same">): PlateResult =>
  c.same === null ? "missed" : c.same ? "same" : "different";

/** How many of each result, and how many the camera read at all. */
export function tally(checks: readonly Pick<PlateCheck, "same">[]) {
  const n = { same: 0, different: 0, missed: 0 };
  for (const c of checks) n[resultOf(c)] += 1;
  return { ...n, read: n.same + n.different };
}
