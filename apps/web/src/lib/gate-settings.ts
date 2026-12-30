import { call, send } from "./call";

/** SOP-OPS-002's switches (docs/FLOW-GATE.md, Alur SOP): the Manager answers a HOLD, the facility, the crew, the exit records, GI to the cloud. */
export type SopSwitch = "manager_hold" | "facility_check" | "crew_check" | "sop_exit" | "gi_cloud";

/** The Developer's switches for the optional gate checks (Setelan Gate); off: the gate alone. */
export type GateSwitches = Record<
  | "doc_check"
  | "cargo_check"
  | "exit_check"
  | "kir_check"
  | "tag_check"
  | "exit_plate_check"
  | "live_gate"
  | "voice_rfid"
  | "voice_plate"
  | "voice_doc"
  | "voice_face"
  | "voice_gate"
  | "voice_apd"
  | "voice_facility"
  | "voice_plate_spell"
  | "plate_from_rfid"
  | "tablet_register"
  | "event_log"
  | SopSwitch,
  boolean
>;

/** What a Developer saves: tablet_register comes from the cloud (master pull), shown read-only. */
export type EditableSwitches = Omit<GateSwitches, "tablet_register">;

/** The face check's scores (match, liveness, frames) are a tuning aid: shown to a Developer only (Abel 2026-12-15), never before who signed in is known. */
export const showFaceScores = (me: { role: string } | null): boolean => me?.role === "DEVELOPER";

export const gateSettings = {
  get: () => call<GateSwitches>("/gate-settings"),
  save: (switches: EditableSwitches) => call<GateSwitches>("/gate-settings", send("PUT", switches)),
};
