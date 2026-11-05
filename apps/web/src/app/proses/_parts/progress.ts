import type { Visit } from "@/lib/api";

const READINGS = 2; // START and END

export type Progress = "unloadNone" | "unloadStart" | "unloadDone" | "qcNone" | "qcDone";

/** What is still missing inside before lane OUT lets the vehicle go. */
export function progressOf(v: Pick<Visit, "flow" | "unloading" | "qc">): {
  key: Progress;
  done: boolean;
} {
  if (v.flow === "DISPATCH")
    return v.qc ? { key: "qcDone", done: true } : { key: "qcNone", done: false };
  const n = v.unloading.length;
  if (n >= READINGS) return { key: "unloadDone", done: true };
  return { key: n === 0 ? "unloadNone" : "unloadStart", done: false };
}
