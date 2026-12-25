import { describe, expect, it } from "vitest";

import { type Box, clip, Glide, holePath, placeCard, scrollBy, shrink } from "./spot";

const TABLET: Box = { x: 0, y: 0, w: 533, h: 837 };
const LANDSCAPE: Box = { x: 0, y: 0, w: 893, h: 477 };
const CARD = { w: 340, h: 190 };

const overlaps = (a: Box, b: Box) =>
  a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

describe("placeCard", () => {
  it("never covers the light while a side has room, and stays in the window", () => {
    for (const view of [TABLET, LANDSCAPE])
      for (let x = 0; x < view.w - 60; x += 37)
        for (let y = 0; y < view.h - 44; y += 29) {
          const light = { x, y, w: 60, h: 44 };
          const p = placeCard(light, CARD, view, null);
          const card = { x: p.x, y: p.y, ...CARD };
          expect(p.fits, `${view.w} ${x},${y}`).toBe(true);
          expect(overlaps(light, card), `${view.w} ${x},${y}`).toBe(false);
          expect(p.x).toBeGreaterThanOrEqual(view.x);
          expect(p.x + CARD.w).toBeLessThanOrEqual(view.x + view.w);
          expect(p.y).toBeGreaterThanOrEqual(view.y);
          expect(p.y + CARD.h).toBeLessThanOrEqual(view.y + view.h);
        }
  });

  it("keeps its side while that has room", () => {
    const light = { x: 200, y: 400, w: 60, h: 40 };
    expect(placeCard(light, CARD, TABLET, null).side).toBe("below");
    expect(placeCard(light, CARD, TABLET, "above").side).toBe("above");
  });

  it("does not stand beside the light when it is taller than what is in view", () => {
    const strip = { x: 0, y: 73, w: 894, h: 145 }; // on its side, the keyboard up
    const field = { x: 504, y: 115, w: 337, h: 61 };
    expect(placeCard(field, { w: 400, h: 173 }, strip, null).fits).toBe(false);
    expect(placeCard(field, { w: 400, h: 44 }, strip, null)).toMatchObject({
      side: "left",
      fits: true,
    });
  });

  it("goes to the middle with nothing lit, and says when no side fits", () => {
    expect(placeCard(null, CARD, TABLET, "below").side).toBeNull();
    expect(placeCard({ x: 10, y: 10, w: 500, h: 800 }, CARD, TABLET, null).fits).toBe(false);
  });
});

describe("scrollBy", () => {
  it("leaves a light that is in view with its card, and brings one that is not", () => {
    expect(scrollBy({ x: 10, y: 100, w: 200, h: 44 }, CARD, TABLET)).toBe(0);
    const light = { x: 10, y: 1400, w: 200, h: 44 };
    const by = scrollBy(light, CARD, TABLET);
    const after = { ...light, y: light.y - by };
    expect(placeCard(after, CARD, TABLET, null).fits).toBe(true);
    expect(after.y).toBeGreaterThan(0);
    expect(scrollBy(after, CARD, TABLET)).toBe(0);
  });

  it("puts a light too tall for the card at the top", () => {
    const by = scrollBy({ x: 0, y: 900, w: 500, h: 800 }, CARD, TABLET);
    expect(900 - by).toBe(10);
  });
});

describe("the hole", () => {
  it("is nothing once closed, and never rounder than it is big", () => {
    const whole = "M0 0H533V837H0Z";
    expect(holePath(TABLET, shrink({ x: 10, y: 10, w: 90, h: 40 }, 0), 14)).toBe(whole);
    expect(holePath(TABLET, { x: 10, y: 10, w: 8, h: 8 }, 14)).toContain("a4 4");
  });

  it("is cut at the window's edge", () => {
    expect(clip({ x: -10, y: 800, w: 100, h: 100 }, TABLET)).toEqual({
      x: 0,
      y: 800,
      w: 90,
      h: 37,
    });
  });
});

describe("Glide", () => {
  it("follows small steps at once and eases a leap without a snap", () => {
    const g = new Glide(24, 300);
    g.jump([0, 0]);
    expect(g.next([10, 0], 0)).toEqual([10, 0]);
    let last = 10;
    for (let now = 16; now <= 400; now += 16) {
      const [x = 0] = g.next([400, 0], now);
      expect(x).toBeGreaterThanOrEqual(last);
      expect(x - last).toBeLessThan(75); // 390 px over 300 ms: the fastest frame of the ease
      last = x;
    }
    expect(last).toBe(400);
    expect(g.moving).toBe(false);
  });

  it("turns from where it is when the goal leaps again on the way", () => {
    const g = new Glide(24, 300);
    g.jump([0]);
    g.next([300], 0);
    const [mid = 0] = g.next([300], 150);
    const [turned = 0] = g.next([0], 166);
    expect(Math.abs(turned - mid)).toBeLessThan(5);
  });

  it("does not move by steps when motion is reduced", () => {
    const g = new Glide(24, 0);
    g.jump([0]);
    expect(g.next([500], 5)).toEqual([500]);
  });
});
