// The barrier relays on the Perangkat page's tab Palang (edge api/barrier.py).

import type { BarrierChoice } from "./barrier-rules";
import { call } from "./call";

export type BarrierRelay = {
  lane: string;
  module: string;
  driver: "modbus_tcp" | "usb_hid" | "esp32_http" | "sim";
  coils: number[]; // raise relays: [left] on a one-barrier lane, [left, right] on a two-barrier one
  close_coils: number[]; // lower relays, same order; empty when the lane has none
  ok: boolean | null; // the module's last command answered; null: sim, no relay to try
  relays: string | null; // esp32_http: relays 1-4 as it just answered, "1000" = relay 1 on
};

/** open raises a barrier, close lowers it. */
export type BarrierMove = "open" | "close";

export const barrier = {
  list: () => call<BarrierRelay[]>("/io/barriers"),
  move: (lane: string, move: BarrierMove, which: BarrierChoice = "both") =>
    call<void>(`/io/barriers/${encodeURIComponent(lane)}/${move}?which=${which}`, {
      method: "POST",
    }),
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
