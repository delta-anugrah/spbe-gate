/** Flags the screens never show: ANPR_MISS (dropped by PR #180) may still sit on old passes and visits, and a plate camera failure stays off the gate keeper's screen (Abel 2026-12-23). */
export const HIDDEN_FLAGS: readonly string[] = ["ANPR_MISS"];

/** The flags as the screens show them. */
export const shownFlags = (flags: readonly string[]): string[] =>
  flags.filter((f) => !HIDDEN_FLAGS.includes(f));
