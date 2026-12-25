// Perangkat's tab Cek Kamera Plat: what the plate camera read of each truck its tag named (edge gate_events ANPR).

import { API, call } from "./call";

/** One picture the plate read looked at, by the PC's own model or by Claude. */
export type PlateTry = {
  n: number;
  ts: string;
  by: "local" | "claude";
  plate: string | null; // null: no plate in what it read
  text: string; // as the model read it
  kept: boolean; // a picture from before the tag, which may show the truck before
  same: boolean | null;
};

export type PlateCheck = {
  id: string;
  attempt: string;
  ts: string;
  lane: string;
  tag: string | null; // the plate of the tag's vehicle; null: no tag named it
  camera: string | null; // null: the camera read none
  same: boolean | null;
  claude: boolean; // read by Claude, not by the PC
  tries: PlateTry[];
};

export type PlateResult = "same" | "different" | "missed";

export const plateChecks = (day: string) => call<PlateCheck[]>(`/plate-checks?day=${day}`);

export const resultOf = (c: Pick<PlateCheck, "same">): PlateResult =>
  c.same === null ? "missed" : c.same ? "same" : "different";

/** How many of each result, and how many the camera read at all. */
export function tally(checks: readonly Pick<PlateCheck, "same">[]) {
  const n = { same: 0, different: 0, missed: 0 };
  for (const c of checks) n[resultOf(c)] += 1;
  return { ...n, read: n.same + n.different };
}

export type TryRow = PlateTry & Pick<PlateCheck, "attempt" | "lane" | "tag">;
export type TryResult = PlateResult | "unknown"; // unknown: a plate, but no tag to judge it by

export const tryPhotoUrl = (r: Pick<TryRow, "attempt" | "n">) =>
  `${API}/plate-checks/${encodeURIComponent(r.attempt)}/${r.n}.jpg`;

export const tryResult = (r: Pick<PlateTry, "plate" | "same">): TryResult =>
  r.plate !== null && r.same === null ? "unknown" : resultOf({ same: r.same });

/** Every try of the day's passes, the newest pass first, its tries in order. */
export const triesOf = (checks: readonly PlateCheck[]): TryRow[] =>
  checks.flatMap(({ attempt, lane, tag, tries }) =>
    tries.map((t) => ({ ...t, attempt, lane, tag })),
  );

/** One model's results over the tries a tag can judge; a picture from before the tag may be of another truck. */
export const tallyBy = (rows: readonly TryRow[], by: PlateTry["by"]) =>
  tally(rows.filter((r) => r.by === by && r.tag !== null && !r.kept));
