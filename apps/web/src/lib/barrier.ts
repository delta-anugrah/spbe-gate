// The barrier relays on the Perangkat page's tab Palang (edge api/barrier.py).

import { z } from "zod";

import { BARRIER_CHOICES, type BarrierChoice } from "./barrier-rules";
import { call, send } from "./call";
import { REASON_MIN, UNSAFE } from "./reason-min";

export type BarrierRelay = {
  lane: string;
  module: string;
  driver: "modbus_tcp" | "usb_hid" | "esp32_http" | "sim";
  coils: number[]; // raise relays: [left] on a one-barrier lane, [left, right] on a two-barrier one
  close_coils: number[]; // lower relays, same order; empty when the lane has none
  ok: boolean | null; // the module's last command answered; null: sim, no relay to try
  relays: string | null; // esp32_http: relays 1-4 as it just answered, "1000" = relay 1 on
  emergency: EmergencyHold; // Palang Darurat's hold: the automatic close skipped while held
  holdable: boolean; // Palang Darurat can hold it up: only with lowering relays, else it closes by itself
};

/** A Palang Darurat Naik holds the portal up until a Turun or Selesai darurat (edge memory: a restart ends it). */
export type EmergencyHold = { held: boolean; since: string | null }; // since: UTC ISO

/** One lane's loop detector on the Perangkat page's tab Loop (edge GET /io/loops). */
export type LoopView = {
  lane: string;
  module: string;
  loop_input: number;
  sensor: boolean; // false: no loop detector wired, the tablet's Tiba/Selesai is the loop
  state: "occupied" | "clear" | null; // as the gate uses it; null: not read yet
  unreadable: boolean; // the module's last loop read failed
  since: string | null; // UTC ISO, when the state last changed
};

/** The developer's bridge to the ESP32 relay from the tablet or a laptop (edge devices/esp32_bridge.py). */
export type Esp32Access = {
  available: boolean; // an ESP32 relay is in the edge config
  active: boolean;
  until: string | null; // UTC ISO, when it switches itself off
  url: string; // what the tablet or laptop opens while active
  target: string | null; // the ESP32's own host:port, unreachable from the hotspot
};

/** One message between the PC and the ESP32 (edge devices/esp32_traffic.py). */
export type TrafficEntry = {
  ts: string; // UTC ISO
  direction: "out" | "in"; // out: the PC's command; in: what the board sent the PC
  text: string;
  answer: string | null; // out: the board's answer or the error
  ok: boolean; // out: answered; in: its X-Key matched (or none is set)
  source: string | null; // in: the sender's address
};

export type Esp32Traffic = {
  available: boolean; // an ESP32 relay runs on this edge
  entries: TrafficEntry[]; // newest first, the last 50
  inbox_active: boolean;
  inbox_until: string | null; // UTC ISO
  inbox_url: string; // what the firmware sends to
};

/** A portal's relay numbers as the edge keeps them over its config.yaml. */
export type Relays = { coils: number[]; close_coils: number[] };

/** The relay form as typed, per barrier: raise and lower ("" for no lower relay). */
export type RelayDraft = { up: string[]; down: string[] };

const RELAY = /^\d{1,2}$/;

export function relayDraft(r: BarrierRelay): RelayDraft {
  return {
    up: r.coils.map(String),
    down: r.coils.map((_, i) => r.close_coils[i]?.toString() ?? ""),
  };
}

/** The draft as numbers, or null: every raise filled, lowers all filled or all empty. */
export function relayInput(d: RelayDraft): Relays | null {
  const filled = d.down.filter((v) => v.trim() !== "");
  if (!d.up.every((v) => RELAY.test(v.trim()))) return null;
  if (filled.length !== 0 && filled.length !== d.down.length) return null;
  if (!filled.every((v) => RELAY.test(v.trim()))) return null;
  return { coils: d.up.map(Number), close_coils: filled.map(Number) };
}

/** One lowering relay for both barriers: lowering either lowers both. */
export const sharedClose = (r: BarrierRelay) =>
  r.close_coils.length > 1 && new Set(r.close_coils).size === 1;

/** open raises a barrier, close lowers it. */
export type BarrierMove = "open" | "close";

export interface BarrierAction {
  which: BarrierChoice;
  move: BarrierMove;
  label:
    | "left_up"
    | "left_down"
    | "right_up"
    | "right_down"
    | "both_up"
    | "both_down"
    | "raise"
    | "lower";
}
// a two-barrier lane raises or lowers each side, or both at once; a one-barrier lane its only barrier ("both")
const TWO: readonly BarrierAction[] = [
  { which: "left", move: "open", label: "left_up" },
  { which: "left", move: "close", label: "left_down" },
  { which: "right", move: "open", label: "right_up" },
  { which: "right", move: "close", label: "right_down" },
  { which: "both", move: "open", label: "both_up" },
  { which: "both", move: "close", label: "both_down" },
];
// one lowering relay for both barriers (close_coils [3, 3]): a single "both down"
const SHARED: readonly BarrierAction[] = [
  { which: "left", move: "open", label: "left_up" },
  { which: "right", move: "open", label: "right_up" },
  { which: "both", move: "open", label: "both_up" },
  { which: "both", move: "close", label: "both_down" },
];
const ONE: readonly BarrierAction[] = [
  { which: "both", move: "open", label: "raise" },
  { which: "both", move: "close", label: "lower" },
];

/** The buttons a portal gets, on Perangkat's tab Palang and in Palang Darurat. */
export const barrierActions = (r: BarrierRelay): readonly BarrierAction[] =>
  r.coils[1] === undefined ? ONE : sharedClose(r) ? SHARED : TWO;

/** A lowering whose relay is not set (io.close_coils): its button shows greyed out. */
export const noCloseRelay = (r: BarrierRelay, a: BarrierAction): boolean =>
  a.move === "close" && r.close_coils[a.which === "right" ? 1 : 0] === undefined;

/** Palang Darurat's press: raise (and hold), lower, or end the hold without moving anything. */
export type EmergencyAction = BarrierMove | "end_hold";
export const EMERGENCY_REASON_MAX = 500;
export const emergencySchema = z.object({
  action: z.enum(["open", "close", "end_hold"]),
  which: z.enum(BARRIER_CHOICES),
  reason: z
    .string()
    .trim()
    .min(REASON_MIN)
    .max(EMERGENCY_REASON_MAX)
    .refine((text) => !UNSAFE.test(text), "UNSAFE_TEXT"), // as the edge's aman()
  // a close on a portal with a lane that reads no loop: true only after the gate keeper looked (else 409 NO_LOOP_CONFIRM)
  confirm_no_loop: z.boolean().optional(),
});
export type EmergencyInput = z.infer<typeof emergencySchema>;

export const barrier = {
  list: () => call<BarrierRelay[]>("/io/barriers"),
  loops: () => call<LoopView[]>("/io/loops"),
  // confirmNoLoop: the staff looked under a portal with a lane that reads no loop (else its close is 409 NO_LOOP_CONFIRM)
  move: (lane: string, move: BarrierMove, which: BarrierChoice = "both", confirmNoLoop = false) =>
    call<void>(
      `/io/barriers/${encodeURIComponent(lane)}/${move}?which=${which}${confirmNoLoop ? "&confirm_no_loop=true" : ""}`,
      { method: "POST" },
    ),
  emergency: (lane: string, input: EmergencyInput) =>
    call<void>(
      `/io/barriers/${encodeURIComponent(lane)}/emergency`,
      send("POST", emergencySchema.parse(input)),
    ),
  setRelays: (lane: string, relays: Relays) =>
    call<void>(`/io/barriers/${encodeURIComponent(lane)}/relays`, send("PUT", relays)),
  esp32Access: () => call<Esp32Access>("/io/esp32-access"),
  traffic: () => call<Esp32Traffic>("/io/esp32-traffic"),
  setInbox: (on: boolean) => call<Esp32Traffic>("/io/esp32-traffic/inbox", send("POST", { on })),
  setEsp32Access: (on: boolean) => call<Esp32Access>("/io/esp32-access", send("POST", { on })),
};

/** A row of the Palang tab: one lane, or a portal several lanes share (IN-1 and OUT-1 on the same relays). */
export type BarrierPortal = BarrierRelay & { lanes: string[] };

/** One row per physical portal: lanes on the same module, raise and lower relays become one, in first-seen order. */
export function portals(relays: BarrierRelay[]): BarrierPortal[] {
  const out = new Map<string, BarrierPortal>();
  for (const r of relays) {
    const k = `${r.module}|${r.coils.join(",")}|${r.close_coils.join(",")}`;
    const seen = out.get(k);
    if (!seen) out.set(k, { ...r, lanes: [r.lane] });
    else {
      seen.lanes.push(r.lane);
      if (r.emergency.held && !seen.emergency.held) seen.emergency = r.emergency; // held on any of its lanes
    }
  }
  return [...out.values()];
}

/** "1" for lanes IN-1 and OUT-1, null when their numbers differ (the row then lists the lanes). */
export function portalNumber(lanes: string[]): string | null {
  const nums = new Set(lanes.map((l) => l.split("-").pop()));
  return nums.size === 1 ? [...nums][0]! : null;
}
