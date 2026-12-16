// The barrier relays on the Perangkat page's tab Palang (edge api/barrier.py).

import type { BarrierChoice } from "./barrier-rules";
import { call } from "./call";

export type BarrierRelay = {
  lane: string;
  module: string;
  driver: "modbus_tcp" | "usb_hid" | "esp32_http" | "sim";
  coils: number[]; // [left] on a one-barrier lane, [left, right] on a two-barrier one
  ok: boolean | null; // the module's last command answered; null: sim, no relay to try
  relays: string | null; // esp32_http: relays 1-4 as it just answered, "1000" = relay 1 on
};

export const barrier = {
  list: () => call<BarrierRelay[]>("/io/barriers"),
  open: (lane: string, which: BarrierChoice = "both") =>
    call<void>(`/io/barriers/${encodeURIComponent(lane)}/open?which=${which}`, { method: "POST" }),
};
