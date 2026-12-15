import { call, send } from "./call";

/** The Developer's switches for the optional gate checks (Setelan Gate); off: the gate alone. */
export type GateSwitches = Record<
  "doc_check" | "cargo_check" | "exit_check" | "kir_check" | "tag_check" | "live_gate",
  boolean
>;

export const gateSettings = {
  get: () => call<GateSwitches>("/gate-settings"),
  save: (switches: GateSwitches) => call<GateSwitches>("/gate-settings", send("PUT", switches)),
};
