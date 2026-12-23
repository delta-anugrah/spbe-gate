/** A lane's gate mode (Abel 2026-12-23): Otomatis takes every tag, Manual only in the "Mulai scan" window. */

import type { Lane } from "./api";
import { call, send } from "./call";

export type LaneMode = "AUTO" | "MANUAL";

export type LaneModeState = {
  mode: LaneMode; // MANUAL: an idle lane takes a tag only after "Mulai scan"
  scan_left_s: number | null; // the open "Mulai scan" window's seconds left; null: none open
};

export const LANE_MODES: readonly LaneMode[] = ["AUTO", "MANUAL"];

const path = (id: string, action: string) => `/lanes/${encodeURIComponent(id)}/${action}`;

export const laneMode = {
  set: (id: string, mode: LaneMode) => call<Lane>(path(id, "mode"), send("PUT", { mode })),
  scan: (id: string) => call<Lane>(path(id, "scan"), { method: "POST" }),
  cancel: (id: string) => call<Lane>(path(id, "scan"), { method: "DELETE" }),
};

/** The red Manual banner: on for the whole time the lane is Manual, a pass running included; it has no close. */
export const manualBanner = (lane: Pick<Lane, "mode">): boolean => lane.mode === "MANUAL";

/** What the scan button shows: none on Otomatis or while a pass runs, else Mulai scan or the open window's countdown. */
export function scanButton(
  lane: Pick<Lane, "mode" | "state" | "scan_left_s">,
): "start" | "scanning" | null {
  if (lane.mode !== "MANUAL" || lane.state !== "IDLE") return null;
  return lane.scan_left_s === null ? "start" : "scanning";
}
