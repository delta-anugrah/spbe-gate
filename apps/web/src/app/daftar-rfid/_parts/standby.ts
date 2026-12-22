import type { Vehicle } from "@/lib/api";
// relative: the unit tests resolve no "@/" alias for a value import
import {
  activeTags,
  MAX_TAGS,
  ownerOf,
  type ReaderLive,
  type RfidReader,
  type TagSide,
} from "../../../lib/rfid";

/** A tag one of the readers on standby picked up: where (reader, antenna, its lane or the desk) and who holds it, if anyone. */
export type Detected = {
  epc: string;
  reader: string; // RFID-001
  readerName: string;
  antenna: number;
  lane: string | null; // IN-1, OUT-1; null: a desk antenna
  owner: Vehicle | undefined;
  strength: number; // 0..100
  rssi: number | null;
};

/** Every tag the enabled readers read now, once per EPC (the strongest read wins), with its place and owner. */
export function detected(
  live: ReaderLive[],
  readers: RfidReader[],
  vehicles: Vehicle[],
): Detected[] {
  const best = new Map<string, Detected>();
  for (const r of live) {
    const set = readers.find((x) => x.code === r.code && x.enabled);
    if (!set) continue;
    for (const read of r.reads) {
      const seen = best.get(read.epc);
      if (seen && seen.strength >= read.strength) continue;
      const lane = set.antennas.find((a) => a.antenna === read.antenna)?.lane_code ?? null;
      best.set(read.epc, {
        epc: read.epc,
        reader: set.code,
        readerName: set.name,
        antenna: read.antenna,
        lane,
        owner: ownerOf(vehicles, read.epc),
        strength: read.strength,
        rssi: read.rssi,
      });
    }
  }
  return [...best.values()];
}

/** The tags that came in after standby started: not seen then (`before`), not set aside with Batal (`skipped`). */
export function arrivals(
  now: Detected[],
  before: ReadonlySet<string>,
  skipped: ReadonlySet<string>,
) {
  return now.filter((d) => !before.has(d.epc) && !skipped.has(d.epc));
}

/** `set` without the tags no longer read, the same set when none left (no redraw). */
export function stillHere(set: Set<string>, here: ReadonlySet<string>): Set<string> {
  const next = new Set([...set].filter((epc) => here.has(epc)));
  return next.size === set.size ? set : next;
}

/** Standby's memory: the tags there when it started (null: no vehicle picked) and the ones set aside with Batal. */
export type Marks = { before: Set<string> | null; skipped: Set<string> };

/** The marks without the tags no longer read (a tag taken away and held up again counts as new); the same object when nothing went. */
export function forget(m: Marks, here: ReadonlySet<string>): Marks {
  const before = m.before && stillHere(m.before, here);
  const skipped = stillHere(m.skipped, here);
  return before === m.before && skipped === m.skipped ? m : { before, skipped };
}

/** What standby does with the new tags: wait, ask to confirm the one free tag, say whose it is, or ask to keep one. */
export function nextStep(fresh: Detected[]) {
  if (fresh.length === 0) return { kind: "wait" } as const;
  if (fresh.length > 1) return { kind: "many", tags: fresh } as const;
  const [tag] = fresh as [Detected];
  return tag.owner ? ({ kind: "taken", tag } as const) : ({ kind: "confirm", tag } as const);
}

/** The side of the vehicle this read tag is on (its owner's ACTIVE tag); null: no side stored, or no owner. */
export const sideOf = (d: Detected): TagSide | null =>
  d.owner?.tags.find((t) => t.epc === d.epc && t.status === "ACTIVE")?.side ?? null;

/** Vehicles a tag can go to: active, with fewer than MAX_TAGS active tags (a third is refused, `TAG_LIMIT`). */
export const untagged = (vehicles: Vehicle[]): Vehicle[] =>
  vehicles.filter((v) => v.status === "ACTIVE" && activeTags(v).length < MAX_TAGS);
