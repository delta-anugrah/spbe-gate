// Perangkat's tab Riwayat Putus: when each device went down and came back (edge device_history.py).

import { call } from "./call";

/** The edge's kind of a device -> its status light's name (messages `shell`). */
export const KIND_LABEL = {
  rfid: "rfidReader",
  anpr: "plateCamera",
  io: "ioModule",
  cameras: "faceCamera",
} as const;
export type DeviceKind = keyof typeof KIND_LABEL;
export const KINDS = Object.keys(KIND_LABEL) as DeviceKind[];

export type Outage = {
  id: string;
  kind: DeviceKind;
  code: string;
  down: string;
  up: string | null; // null: still down
  removed: boolean; // it ended because the device was taken off the list
  seconds: number; // until now while it is still down
};

export type OutageState = "ongoing" | "back" | "removed";

export const outages = (from: string, to: string) =>
  call<Outage[]>(`/device-outages?from=${from}&to=${to}`);

export const stateOf = (o: Pick<Outage, "up" | "removed">): OutageState => {
  if (o.up === null) return "ongoing";
  return o.removed ? "removed" : "back";
};

const MINUTE = 60;
const HOUR = 3600;
const DAY = 86_400;

/** A length of time in its two largest units: 5400 is 1 hour and 30 minutes. */
export function lengthOf(seconds: number) {
  if (seconds >= DAY)
    return {
      unit: "days",
      count: Math.floor(seconds / DAY),
      rest: Math.floor((seconds % DAY) / HOUR),
    } as const;
  if (seconds >= HOUR)
    return {
      unit: "hours",
      count: Math.floor(seconds / HOUR),
      rest: Math.floor((seconds % HOUR) / MINUTE),
    } as const;
  if (seconds >= MINUTE)
    return {
      unit: "minutes",
      count: Math.floor(seconds / MINUTE),
      rest: seconds % MINUTE,
    } as const;
  return { unit: "seconds", count: seconds, rest: 0 } as const;
}
