// The load pictures: how full a skid tank is, and where an agent truck's cylinders stand.

export const PERCENT = 100;

/** The truck bed in cylinders: columns along the truck, rows across it, layers up. */
export const BED = { cols: 14, rows: 10, layers: 4 } as const;
export const BED_SIZE = BED.cols * BED.rows * BED.layers; // 560 tabung 3 kg, a full LO

const PER_LAYER = BED.cols * BED.rows;

export interface Slot {
  col: number; // 0 at the tail, the last next to the cab
  row: number; // 0 nearest the eye
  layer: number; // 0 on the bed
}

/** A typed amount as a number, 0 while the field is empty or not a number. */
export const amountOf = (text: string): number => Math.max(Number(text) || 0, 0);

/** `amount` as a share of `capacity`, from 0 (empty) to 1 (full). */
export function fillRatio(amount: number, capacity: number): number {
  if (!(capacity > 0) || !(amount > 0)) return 0;
  return Math.min(amount / capacity, 1);
}

const onBed = (count: number): number => Math.min(Math.max(Math.floor(count) || 0, 0), BED_SIZE);

/** The layers a load of `count` cylinders takes. */
export const layersOf = (count: number): number => Math.ceil(onBed(count) / PER_LAYER);

/** The first `count` cylinders, loaded from the cab back a layer at a time, in drawing order (lower layers, back rows first). */
export function cylinderSlots(count: number): Slot[] {
  const slots = Array.from({ length: onBed(count) }, (_, i): Slot => {
    const inLayer = i % PER_LAYER;
    return {
      col: BED.cols - 1 - Math.floor(inLayer / BED.rows),
      row: inLayer % BED.rows,
      layer: Math.floor(i / PER_LAYER),
    };
  });
  return slots.sort((a, b) => a.layer - b.layer || b.row - a.row || a.col - b.col);
}
