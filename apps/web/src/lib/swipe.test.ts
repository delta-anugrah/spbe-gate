import { describe, expect, it } from "vitest";
import { SWIPE, type SwipeTrack, swipeWay } from "./swipe";

const WIDTH = 800; // a tablet: 10% is 80 px
const swipe = (over: Partial<SwipeTrack>): SwipeTrack => ({
  x0: 400,
  y0: 300,
  x: 400,
  y: 300,
  ms: 200,
  width: WIDTH,
  ...over,
});

describe("swipeWay", () => {
  it("goes back on a left-to-right swipe and forward on a right-to-left one", () => {
    expect(swipeWay(swipe({ x: 600 }))).toBe("back");
    expect(swipeWay(swipe({ x: 200 }))).toBe("forward");
  });

  it("ignores a tap and a swipe shorter than the minimum", () => {
    expect(swipeWay(swipe({}))).toBeNull();
    expect(swipeWay(swipe({ x: 400 + SWIPE.minPx - 1 }))).toBeNull();
    expect(swipeWay(swipe({ x: 400 + SWIPE.minPx }))).toBe("back");
  });

  it("needs a longer swipe on a wide screen", () => {
    expect(swipeWay(swipe({ width: 1600, x0: 800, x: 900 }))).toBeNull();
    expect(swipeWay(swipe({ width: 1600, x0: 800, x: 960 }))).toBe("back");
  });

  it("ignores a mostly vertical move: that is a scroll", () => {
    expect(swipeWay(swipe({ x: 600, y: 400 }))).toBeNull(); // dx 200 = 2 * dy 100
    expect(swipeWay(swipe({ x: 600, y: 399 }))).toBe("back");
  });

  it("ignores a slow drag", () => {
    expect(swipeWay(swipe({ x: 600, ms: SWIPE.maxMs + 1 }))).toBeNull();
    expect(swipeWay(swipe({ x: 600, ms: SWIPE.maxMs }))).toBe("back");
  });

  it("leaves a swipe from either screen edge to Android's own back gesture", () => {
    expect(swipeWay(swipe({ x0: SWIPE.edge - 1, x: 300 }))).toBeNull();
    expect(swipeWay(swipe({ x0: WIDTH - SWIPE.edge + 1, x: 500 }))).toBeNull();
    expect(swipeWay(swipe({ x0: SWIPE.edge, x: 300 }))).toBe("back");
  });
});
