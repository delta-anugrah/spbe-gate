import { describe, expect, it } from "vitest";

import { BED, BED_SIZE, cylinderSlots, fillRatio, layersOf } from "./load";

const LAYER = BED.cols * BED.rows;

describe("load pictures", () => {
  it("fills a tank by its share of the capacity, never past full nor below empty", () => {
    expect(fillRatio(12_000, 20_000)).toBe(0.6);
    expect(fillRatio(25_000, 20_000)).toBe(1);
    expect(fillRatio(-5, 20_000)).toBe(0);
    expect(fillRatio(5, 0)).toBe(0);
    expect(fillRatio(Number.NaN, 20_000)).toBe(0);
  });

  it("loads cylinders from the cab back, one layer at a time", () => {
    const firstColumn = cylinderSlots(BED.rows);
    const onTop = cylinderSlots(LAYER + 1).filter((s) => s.layer === 1);

    expect(firstColumn.every((s) => s.col === BED.cols - 1 && s.layer === 0)).toBe(true);
    expect(onTop).toEqual([{ col: BED.cols - 1, row: 0, layer: 1 }]);
    expect([layersOf(0), layersOf(LAYER), layersOf(LAYER + 1)]).toEqual([0, 1, 2]);
  });

  it("holds no more than the bed, and draws lower layers and back rows first", () => {
    const all = cylinderSlots(BED_SIZE + 50);
    const depth = all.map((s) => s.layer * BED.rows + (BED.rows - 1 - s.row));

    expect(all).toHaveLength(BED_SIZE);
    expect(depth).toEqual([...depth].sort((a, b) => a - b));
    expect(cylinderSlots(-3)).toEqual([]);
  });
});
