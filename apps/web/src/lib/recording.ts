// Perangkat's tab Rekaman: the recorder's status from the edge (GET /recording) and each plate camera's switch.

import { call, send } from "./call";

export type RecordingCamera = {
  id: string;
  code: string;
  name: string;
  lane: string;
  enabled: boolean;
  recording: boolean; // the switch (anpr_cameras.recording)
  active: boolean; // the recorder is writing it now
  newest: { file: string; at: string; bytes: number } | null;
  bytes: number; // its folder
};

export type RecordingStatus = {
  configured: boolean;
  mode: "gerakan" | "terus"; // only clips with a plate read, or everything
  piece_s: number; // the length of one file in that mode
  max_gb: number;
  min_free_gb: number;
  total_bytes: number;
  free_bytes: number | null;
  cameras: RecordingCamera[];
};

export const recording = {
  status: () => call<RecordingStatus>("/recording"),
  // through the web server, which audits it; never under /api/anpr/ (the plat feature reads all of that)
  set: (id: string, on: boolean) =>
    call<void>(`/anpr-cameras/${id}/recording`, send("PUT", { recording: on })),
};

export type RecordingLook = "on" | "idle" | "off";

/** Merekam (writing now), Tidak merekam (switched on, not writing), Mati (switched off). */
export const lookOf = (c: RecordingCamera): RecordingLook =>
  !c.recording ? "off" : c.active ? "on" : "idle";

// decimal, as the recorder counts max_gb (edge recording.py): a full folder reads 100 of 100 GB
const MB = 1_000_000;
const GB = 1_000_000_000;
export const mbOf = (bytes: number): number => bytes / MB;
export const gbOf = (bytes: number): number => bytes / GB;

const MINUTE_S = 60;
/** A file's length for the screen: whole minutes as minutes, anything else in seconds. */
export const lengthOf = (seconds: number): { n: number; unit: "minute" | "second" } =>
  seconds % MINUTE_S === 0
    ? { n: seconds / MINUTE_S, unit: "minute" }
    : { n: seconds, unit: "second" };
