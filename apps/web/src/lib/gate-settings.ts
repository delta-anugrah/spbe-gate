import { call, send } from "./call";

/** The Developer's switches for the optional gate checks (Setelan Gate); off: the gate alone. */
export type GateSwitches = Record<
  | "doc_check"
  | "cargo_check"
  | "exit_check"
  | "kir_check"
  | "tag_check"
  | "live_gate"
  | "voice_rfid"
  | "voice_plate"
  | "voice_doc"
  | "voice_face"
  | "voice_gate",
  boolean
>;

/** The face check's scores (match, liveness, frames) are a tuning aid: shown to a Developer only (Abel 2026-12-15), never before who signed in is known. */
export const showFaceScores = (me: { role: string } | null): boolean => me?.role === "DEVELOPER";

export const gateSettings = {
  get: () => call<GateSwitches>("/gate-settings"),
  save: (switches: GateSwitches) => call<GateSwitches>("/gate-settings", send("PUT", switches)),
};
