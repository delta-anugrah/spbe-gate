/** Where the lesson's light and its card go: plain geometry, in the window's pixels. */

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}
export type Size = Pick<Box, "w" | "h">;
export type Side = "below" | "above" | "right" | "left";
export interface Place {
  x: number;
  y: number;
  side: Side | null; // null: in the middle, with nothing lit
  fits: boolean; // false: no side has the room, the card covers part of the light
}

const HALF = 2;
const GAP = 16; // between the light and the card
const EDGE = 10; // between the card and the window's edge
const BRIM = 2; // the same where nothing fits: every pixel off the light counts
const SIDES: readonly Side[] = ["below", "above", "right", "left"];

const clamp = (value: number, min: number, max: number): number =>
  Math.min(Math.max(value, min), Math.max(min, max));

export const grow = (b: Box, by: number): Box => ({
  x: b.x - by,
  y: b.y - by,
  w: b.w + by * HALF,
  h: b.h + by * HALF,
});

/** `b` closed onto its middle: 1 whole, 0 a point. */
export const shrink = (b: Box, open: number): Box => ({
  x: b.x + (b.w * (1 - open)) / HALF,
  y: b.y + (b.h * (1 - open)) / HALF,
  w: b.w * open,
  h: b.h * open,
});

/** The part of `b` inside `view`. */
export function clip(b: Box, view: Box): Box {
  const x = Math.max(b.x, view.x);
  const y = Math.max(b.y, view.y);
  return {
    x,
    y,
    w: Math.max(0, Math.min(b.x + b.w, view.x + view.w) - x),
    h: Math.max(0, Math.min(b.y + b.h, view.y + view.h) - y),
  };
}

/** How much room each side of the light has beyond what the card needs; below 0 it does not fit. */
function spare(light: Box, card: Size, view: Box): Record<Side, number> {
  const need = GAP + EDGE;
  const tall = view.h - card.h - EDGE * HALF; // beside the light it still has to stand in view, top to bottom
  return {
    below: view.y + view.h - (light.y + light.h) - card.h - need,
    above: light.y - view.y - card.h - need,
    right: Math.min(tall, view.x + view.w - (light.x + light.w) - card.w - need),
    left: Math.min(tall, light.x - view.x - card.w - need),
  };
}

/** The card beside the light: the side it was on while that has room, else the first that has, else the roomiest. */
export function placeCard(light: Box | null, card: Size, view: Box, was: Side | null): Place {
  const maxX = view.x + view.w - card.w - EDGE;
  const midX = view.x + (view.w - card.w) / HALF;
  const midY = view.y + (view.h - card.h) / HALF;
  if (!light) return { x: midX, y: Math.max(view.y + EDGE, midY), side: null, fits: true };
  const room = spare(light, card, view);
  const order = was ? [was, ...SIDES] : SIDES;
  const fitting = order.find((s) => room[s] >= 0);
  const side = fitting ?? SIDES.reduce((a, b) => (room[b] > room[a] ? b : a));
  const edge = fitting ? EDGE : BRIM;
  const spots: Record<Side, [number, number]> = {
    below: [light.x + (light.w - card.w) / HALF, light.y + light.h + GAP],
    above: [light.x + (light.w - card.w) / HALF, light.y - card.h - GAP],
    right: [light.x + light.w + GAP, light.y + (light.h - card.h) / HALF],
    left: [light.x - card.w - GAP, light.y + (light.h - card.h) / HALF],
  };
  const [x, y] = spots[side];
  return {
    x: clamp(x, view.x + EDGE, maxX),
    y: clamp(y, view.y + edge, view.y + view.h - card.h - edge),
    side,
    fits: fitting !== undefined,
  };
}

/** How far the page should scroll (down is positive) so the light is in `view` with room for the card; 0: leave it. */
export function scrollBy(light: Box, card: Size, view: Box): number {
  const inView = light.y >= view.y && light.y + light.h <= view.y + view.h;
  if (inView && placeCard(light, card, view, null).fits) return 0;
  const both = light.h + GAP + card.h + EDGE;
  // light and card together in the middle; too tall for that, the light at the top
  const top = view.y + Math.max(EDGE, (view.h - both) / HALF);
  return light.y - top;
}

/** The dimmed layer's outline: the whole window less a rounded hole (even-odd), so a tap passes only through the hole. */
export function holePath(window: Size, hole: Box, radius: number): string {
  const { x, y, w, h } = hole;
  const all = `M0 0H${window.w}V${window.h}H0Z`;
  if (w <= 0 || h <= 0) return all;
  const r = Math.min(radius, w / HALF, h / HALF);
  const corner = (dx: number, dy: number) => `a${r} ${r} 0 0 1 ${dx} ${dy}`;
  return `${all}M${x + r} ${y}h${w - r * HALF}${corner(r, r)}v${h - r * HALF}${corner(-r, r)}h${r * HALF - w}${corner(-r, -r)}v${r * HALF - h}${corner(r, -r)}Z`;
}

const EASE_POWER = 3;
/** Slow, fast, slow: 0 to 1. */
export const ease = (t: number): number =>
  t < 1 / HALF ? (t * HALF) ** EASE_POWER / HALF : 1 - ((1 - t) * HALF) ** EASE_POWER / HALF;

const near = (a: readonly number[], b: readonly number[], by: number): boolean =>
  a.every((v, i) => Math.abs(v - (b[i] ?? v)) <= by);

/** Numbers that follow a moving goal: a small step at once (the page scrolling under the light), a leap eased over `ms`. */
export class Glide {
  private from: readonly number[] | null = null;
  private goal: readonly number[] = [];
  private startedAt = 0;
  private at: readonly number[] = [];

  constructor(
    private readonly leap: number, // a goal further away than this glides
    private readonly ms: number,
  ) {}

  get moving(): boolean {
    return this.from !== null;
  }

  /** Put it somewhere at once (nothing is shown yet). */
  jump(to: readonly number[]): void {
    this.at = this.goal = to;
    this.from = null;
  }

  /** Where it is at `now` on its way to `to`, which may itself move meanwhile. */
  next(to: readonly number[], now: number): readonly number[] {
    if (this.at.length === 0) this.jump(to);
    // a second leap on the way starts again from where it is, so it never snaps
    if (!near(to, this.goal, this.leap)) {
      this.from = this.at;
      this.startedAt = now;
    }
    this.goal = to;
    if (!this.from) return (this.at = to);
    const t = this.ms <= 0 ? 1 : (now - this.startedAt) / this.ms;
    if (t >= 1) {
      this.from = null;
      return (this.at = to);
    }
    const from = this.from;
    const k = ease(Math.max(0, t));
    return (this.at = to.map((v, i) => (from[i] ?? v) + (v - (from[i] ?? v)) * k));
  }
}
