import type { VehicleType } from "./api";
import { call, send } from "./call";

/** Which barrier of a two-barrier lane opens; a one-barrier lane always opens its own. */
export type BarrierChoice = "both" | "left" | "right";
export const BARRIER_CHOICES = ["both", "left", "right"] as const;

/** The Developer's barrier per vehicle type (Setelan Gate); the edge reads barrier_rules when it opens. */
export type BarrierRules = Record<Exclude<VehicleType, "OWNER">, BarrierChoice>; // a Truk BPT has no rule: both open

export const barrierRules = {
  get: () => call<BarrierRules>("/barrier-rules"),
  save: (rules: BarrierRules) => call<BarrierRules>("/barrier-rules", send("PUT", rules)),
};
