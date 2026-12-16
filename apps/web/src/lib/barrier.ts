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
