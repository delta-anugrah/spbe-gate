// The guided face capture (SPEC-EDGE §6.4): its progress as the edge reports it, and how much of the ring around the crew's face it fills.

import { call } from "./call";

export type Turn = "LEFT" | "RIGHT"; // the crew's own left or right

export type CaptureProgress = {
  turns: Turn[]; // the head turns asked, in their order; none when the edge runs without liveness
  needed: number; // frontal photos
  photos: number;
  step: "FRONT" | Turn;
  hint: string | null; // why the last frame did not count, as a reason code
};

/** A failed face check's hint code, for its "Penyebab" line: none on a match, nor from an older edge that sends no hint. */
export const failHint = (hint: string | null | undefined, matched: boolean): string | null =>
  matched ? null : (hint ?? null);

const FRONT_SHARE = 0.6; // the frontal photos; the head turns share the rest of the ring

/** The guided capture running on the lane's face camera, or null. */
export const captureProgress = (lane: string) =>
  call<CaptureProgress | null>(`/face/cameras/${encodeURIComponent(lane)}/capture`);

/** The head turns done: the edge asks the turns in order, so the one asked now counts those before it. */
export const turnsDone = (p: CaptureProgress): number =>
  p.step === "FRONT" ? 0 : p.turns.indexOf(p.step);

/** 0 to 1: a running capture's frontal photos, then each head turn done; full once a face is ready. */
export function guideShare(p: CaptureProgress | null, ready: boolean): number {
  if (!p) return ready ? 1 : 0;
  const photos = Math.min(p.photos / p.needed, 1);
  if (p.turns.length === 0) return photos;
  return FRONT_SHARE * photos + ((1 - FRONT_SHARE) * turnsDone(p)) / p.turns.length;
}
