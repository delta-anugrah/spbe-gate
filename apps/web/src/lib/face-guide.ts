// The guided face capture (SPEC-EDGE §6.4): its progress as the edge reports it, and how much of the ring around the crew's face it fills.

import { call } from "./call";

export type CaptureProgress = {
  needed: number; // photos, looking straight at the camera
  photos: number;
  hint: string | null; // why the last frame did not count, as a reason code
};

/** A failed face check's hint code, for its "Penyebab" line: none on a match, nor from an older edge that sends no hint. */
export const failHint = (hint: string | null | undefined, matched: boolean): string | null =>
  matched ? null : (hint ?? null);

/** The guided capture running on the lane's face camera, or null. */
export const captureProgress = (lane: string) =>
  call<CaptureProgress | null>(`/face/cameras/${encodeURIComponent(lane)}/capture`);

/** 0 to 1: a running capture's photos; full once a face is ready. */
export const guideShare = (p: CaptureProgress | null, ready: boolean): number =>
  p ? Math.min(p.photos / p.needed, 1) : Number(ready);
