/** Where a one-finger swipe moves the browser history: left to right goes back, right to left forward. */
export type SwipeWay = "back" | "forward";

/** A finger's start and end on the screen, in CSS pixels, the time between them, and the screen's width. */
export interface SwipeTrack {
  x0: number;
  y0: number;
  x: number;
  y: number;
  ms: number;
  width: number;
}

export const SWIPE = {
  edge: 24, // Android's own edge-swipe back starts here: one swipe must not go back twice
  minPx: 80,
  minShare: 0.1, // of the screen's width, so a wide tablet needs a longer swipe than 80 px
  maxMs: 600,
  ratio: 2, // sideways at least twice as far as up or down, so a scroll never navigates
} as const;

/** The way a finished swipe goes, or null for a tap, a scroll, a slow drag or a swipe from the screen's edge. */
export function swipeWay(s: SwipeTrack): SwipeWay | null {
  if (s.x0 < SWIPE.edge || s.x0 > s.width - SWIPE.edge) return null;
  const dx = s.x - s.x0;
  const dy = s.y - s.y0;
  if (Math.abs(dx) < Math.max(SWIPE.minPx, s.width * SWIPE.minShare)) return null;
  if (Math.abs(dx) <= SWIPE.ratio * Math.abs(dy)) return null;
  if (s.ms > SWIPE.maxMs) return null;
  return dx > 0 ? "back" : "forward";
}
