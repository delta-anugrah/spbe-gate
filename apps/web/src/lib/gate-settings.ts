import { call, send } from "./call";

/** The Developer's switches for the optional gate checks (Setelan Gate); off: the gate alone. */
export type GateSwitches = Record<
  "doc_check" | "cargo_check" | "exit_check" | "kir_check" | "tag_check" | "live_gate",
  boolean
>;

/** The face check's scores (match, liveness, frames) are a demo's test aid: never shown on a real gate, nor before the switches are known. */
export const showFaceScores = (switches: GateSwitches | null): boolean =>
  switches?.live_gate === false;

export const gateSettings = {
  get: () => call<GateSwitches>("/gate-settings"),
  save: (switches: GateSwitches) => call<GateSwitches>("/gate-settings", send("PUT", switches)),
};
