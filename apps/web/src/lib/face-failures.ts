// Perangkat's tab Wajah Gagal: the picture the PC kept of each failed face scan (edge face_failures.py).

import { API, call } from "./call";

export const SCANS = ["register", "gate", "test"] as const;
export type FaceScan = (typeof SCANS)[number];

/** Every reason a face scan or its frames fail with; a newer edge's code reads "other". */
export const REASONS = [
  "NO_MATCH",
  "NOT_LIVE",
  "NO_FACE",
  "TIMEOUT",
  "TOO_SMALL",
  "YAW",
  "DARK",
  "BRIGHT",
  "BLUR",
  "MULTIPLE_FACES",
  "NOT_SAME_FACE",
  "FACE_TAKEN",
] as const;
export type FaceReason = (typeof REASONS)[number] | "other";

export type FaceFailure = {
  id: string;
  ts: string;
  scan: FaceScan;
  reason: string;
  hint: string | null; // why most frames did not count
};

export const faceFailures = () => call<FaceFailure[]>("/face-failures");

export const failurePhotoUrl = (id: string) => `${API}/face-failures/${encodeURIComponent(id)}.jpg`;

/** Why it failed: the reason, then the hint when it says more. */
export function whyOf(f: Pick<FaceFailure, "reason" | "hint">): FaceReason[] {
  const known = (code: string): FaceReason => REASONS.find((r) => r === code) ?? "other";
  const reason = known(f.reason);
  return f.hint === null || f.hint === f.reason ? [reason] : [reason, known(f.hint)];
}
