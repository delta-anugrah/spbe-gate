import type { Document } from "./documents";

/** The truck at the gate as the pick list needs it: its plate and its company's code. */
export type Truck = { plate: string; companyCode: string };

const key = (s: string) => s.replace(/\s+/g, "").toUpperCase();
const MAX = 30; // a long list is no faster than typing

/** The SPA/LO numbers the gate keeper can tap (Abel 2026-12-23): open and valid now, of the type picked, matching
 * what is typed (number, company or plate). A known truck sees only its own: an SPA naming its plate, or any of its
 * company's documents that name no truck; the check at Periksa decides the rest either way. */
export function docPicks(
  docs: readonly Document[],
  pick: { type: string; typed: string; truck: Truck | null; now: Date },
): Document[] {
  const { type, typed, truck, now } = pick;
  const q = key(typed);
  const at = now.getTime();
  return docs
    .filter(
      (d) =>
        d.type === type &&
        d.status === "OPEN" &&
        Date.parse(d.valid_from) <= at &&
        at <= Date.parse(d.valid_to) &&
        (truck === null ||
          (d.vehicle_plate === null
            ? d.company_code === truck.companyCode
            : key(d.vehicle_plate) === key(truck.plate))) &&
        (q === "" || key(`${d.number}${d.company_name}${d.vehicle_plate ?? ""}`).includes(q)),
    )
    .sort((a, b) => Date.parse(a.valid_to) - Date.parse(b.valid_to))
    .slice(0, MAX);
}
