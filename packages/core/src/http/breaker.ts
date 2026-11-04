// managed by project-template: change it upstream
import type { Clock } from "../clock.js";

export type BreakerOptions = { failures: number; resetMs: number };

export interface Breaker {
  /** False while open, and while a half-open trial call is still in flight. */
  allow(): boolean;
  success(): void;
  failure(): void;
}

type State = { kind: "closed"; failures: number } | { kind: "open" | "trial"; since: number };

export function createBreaker(options: BreakerOptions, clock: Clock): Breaker {
  let state: State = { kind: "closed", failures: 0 };
  const now = () => clock.now().getTime();
  const open = () => {
    state = { kind: "open", since: now() };
  };

  return {
    // A trial that never reported back (for example aborted by the caller) is replaced after resetMs.
    allow() {
      if (state.kind === "closed") return true;
      if (now() - state.since < options.resetMs) return false;
      state = { kind: "trial", since: now() };
      return true;
    },
    success() {
      state = { kind: "closed", failures: 0 };
    },
    failure() {
      if (state.kind === "trial") return open();
      if (state.kind !== "closed") return;
      const failures = state.failures + 1;
      if (failures >= options.failures) return open();
      state = { kind: "closed", failures };
    },
  };
}
