// The barrier relays on the Perangkat page's tab Palang (edge api/barrier.py).

import type { BarrierChoice } from "./barrier-rules";
import { call, send } from "./call";

export type BarrierRelay = {
  lane: string;
  module: string;
  driver: "modbus_tcp" | "usb_hid" | "esp32_http" | "sim";
  coils: number[]; // raise relays: [left] on a one-barrier lane, [left, right] on a two-barrier one
  close_coils: number[]; // lower relays, same order; empty when the lane has none
  ok: boolean | null; // the module's last command answered; null: sim, no relay to try
  relays: string | null; // esp32_http: relays 1-4 as it just answered, "1000" = relay 1 on
};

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

export const barrier = {
  list: () => call<BarrierRelay[]>("/io/barriers"),
  loops: () => call<LoopView[]>("/io/loops"),
  move: (lane: string, move: BarrierMove, which: BarrierChoice = "both") =>
    call<void>(`/io/barriers/${encodeURIComponent(lane)}/${move}?which=${which}`, {
      method: "POST",
    }),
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
    if (seen) seen.lanes.push(r.lane);
    else out.set(k, { ...r, lanes: [r.lane] });
  }
  return [...out.values()];
}

/** "1" for lanes IN-1 and OUT-1, null when their numbers differ (the row then lists the lanes). */
export function portalNumber(lanes: string[]): string | null {
  const nums = new Set(lanes.map((l) => l.split("-").pop()));
  return nums.size === 1 ? [...nums][0]! : null;
}
