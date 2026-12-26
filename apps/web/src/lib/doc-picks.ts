import type { Document } from "./documents";

/** The truck at the gate as the pick list needs it: its plate and its company's code. */
export type Truck = { plate: string; companyCode: string };

const key = (s: string) => s.replace(/\s+/g, "").toUpperCase();
const MAX = 30; // a long list is no faster than typing

/** Of the type; any type: what the gate takes, an SPA or an LO. */
const ofType = (d: Document, type: string | null) =>
  type === null ? d.type === "SPA" || d.type === "LO" : d.type === type;

/** The truck's own document, or its company's for any truck; every one while the truck is unknown. */
const forTruck = (d: Document, truck: Truck | null) =>
  truck === null ||
  (d.vehicle_plate === null
    ? d.company_code === truck.companyCode
    : key(d.vehicle_plate) === key(truck.plate));

// open, valid now, of the type, matching the typed text; a known truck sees only its own (Abel 2026-12-23)
export function docPicks(
  docs: readonly Document[],
  pick: { type: string | null; typed: string; truck: Truck | null; now: Date },
): Document[] {
  const { type, typed, truck, now } = pick;
  const q = key(typed);
  const at = now.getTime();
  return docs
    .filter(
      (d) =>
        ofType(d, type) &&
        d.status === "OPEN" &&
        Date.parse(d.valid_from) <= at &&
        at <= Date.parse(d.valid_to) &&
        forTruck(d, truck) &&
        (q === "" || key(`${d.number}${d.company_name}${d.vehicle_plate ?? ""}`).includes(q)),
    )
    .sort((a, b) => Date.parse(a.valid_to) - Date.parse(b.valid_to))
    .slice(0, MAX);
}
