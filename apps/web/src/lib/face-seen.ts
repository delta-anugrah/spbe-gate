// The face in a lane's open preview (SPEC-EDGE §7), for the tablet to draw over the picture itself.

import { call } from "./call";

export type FaceSeen = {
  box: [number, number, number, number] | null; // x, y, w, h as shares of the frame
  ratio: number; // frame width / height
  ok: boolean; // good enough to enroll or verify
  reason: string | null; // why not, as a reason code
};

type Box = NonNullable<FaceSeen["box"]>;

/** Null while no preview of the lane is open. */
export const faceSeen = (lane: string) =>
  call<FaceSeen | null>(`/cameras/${encodeURIComponent(lane)}/face`);

/** A frame of this device's own camera for the lane; back comes the face in it (none with seen false). */
export const pushFrame = (lane: string, device: string, frame: Blob, seen: boolean) =>
  call<FaceSeen | undefined>(
    `/cameras/${encodeURIComponent(lane)}/frame?device=${device}${seen ? "" : "&seen=false"}`,
    { method: "POST", headers: { "Content-Type": frame.type }, body: frame },
  );

/** The box as it shows over a mirrored picture (the front camera, like a phone's selfie view). */
export const mirrored = ([x, y, w, h]: Box): Box => [1 - x - w, y, w, h];
