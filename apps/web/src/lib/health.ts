type ByCode<T> = Record<string, T>;

/** Whether a barrier's relay board does not answer: a barrier command may not move it. */
export const relayDown = (health: Health | null | undefined): boolean =>
  Object.values(health?.io ?? {}).includes(false);

// The status row's /api/health: io modules (all but sim) by id, rfid readers and anpr cameras by code.
export type Health = Partial<Record<"io" | "rfid" | "anpr", ByCode<boolean>>> & {
  db: boolean;
  cameras: ByCode<boolean>;
  outbox?: { pending: number; oldest_age_s: number | null } | null; // null before activation
  cloud_online?: boolean; // agen-lokasi reached the cloud lately (the web adds it, server/cloud.ts cloudHealth)
  // the rest come from newer edges and web: when each was last seen up, by the PC's clock (UTC ISO-8601, null: never)
  last_ok?: { db?: string | null } & Partial<
    Record<"cameras" | "io" | "rfid" | "anpr", ByCode<string | null>>
  >;
  cloud_sync?: {
    report_at: string | null;
    documents_pull_at: string | null;
    master_pull_at: string | null;
  } | null; // null: agen-lokasi did not answer
  checked_at?: string; // the PC's time of this answer
  pemeliharaan?: boolean; // a site PC update holds the lanes: no new vehicle for now
  versi?: string | null; // the release the edge runs; the tablet reloads once it differs from its own
};

const CLOUD_LATE_S = 300; // an event waiting longer: agen-lokasi or the link to the cloud is stuck

/** The Cloud light: red before activation, when agen-lokasi has not reached the cloud lately, or when an event waits too long. */
export function cloudLight(health: Health | null | undefined): {
  ok: boolean;
  inactive?: boolean;
  unsent?: number;
} {
  const outbox = health?.outbox;
  if (!outbox) return { ok: false, inactive: !!health };
  const late = outbox.pending > 0 && (outbox.oldest_age_s ?? 0) >= CLOUD_LATE_S;
  const offline = health?.cloud_online === false;
  return { ok: !late && !offline, unsent: outbox.pending > 0 ? outbox.pending : undefined };
}

export type Light = {
  key: "database" | "ioModule" | "plateCamera" | "rfidReader" | "cloud";
  ok: boolean;
  simulated?: boolean; // no real device set up: red, "simulasi"
  inactive?: boolean; // cloud before activation: red, "Belum aktivasi"
  down?: string[]; // the codes of the devices that are down
  unsent?: number; // cloud: the events still waiting
  last?: string | null; // when last up or synced (null: never); undefined: an older edge or agent says nothing
  times?: [string, string | null][]; // the detail's lines: a device code, or a cloud job, and its time
};

// Codes -> connected; null when none is configured, so the light is not shown.
function devices(byCode: ByCode<boolean> | undefined) {
  const entries = Object.entries(byCode ?? {});
  if (entries.length === 0) return null;
  const down = entries.filter(([, up]) => !up).map(([code]) => code);
  return { ok: down.length === 0, down };
}

const NO_SYNC = { report_at: null, documents_pull_at: null, master_pull_at: null };

function cloud(health: Health | null | undefined): Light {
  const sync = health?.cloud_sync;
  const light: Light = { key: "cloud", ...cloudLight(health) };
  if (sync === undefined) return light;
  const s = sync ?? NO_SYNC;
  return {
    ...light,
    last: sync === null ? undefined : s.report_at, // the agent down: its light says so, no time
    times: [
      ["report", s.report_at],
      ["documents", s.documents_pull_at],
      ["master", s.master_pull_at],
    ],
  };
}

/** Database, RFID, plate camera, cloud always, IO modules when set (no face light: the tablet camera is live only on a face view). */
export function lights(health: Health | null | undefined): Light[] {
  const seen = health?.last_ok;
  const device = (
    key: "plateCamera" | "rfidReader" | "ioModule",
    kind: "anpr" | "rfid" | "io",
  ): Light | null => {
    const set = devices(health?.[kind]);
    if (!set) return key === "ioModule" ? null : { key, ok: false, simulated: !!health };
    if (!seen) return { key, ...set };
    const times = Object.keys(health?.[kind] ?? {}).map((code): [string, string | null] => [
      code,
      seen[kind]?.[code] ?? null,
    ]);
    return { key, ...set, last: oldest(times.map(([, at]) => at)), times };
  };
  const all: (Light | null)[] = [
    { key: "database", ok: health?.db === true, ...(seen && { last: seen.db ?? null }) },
    device("rfidReader", "rfid"),
    device("plateCamera", "anpr"),
    device("ioModule", "io"),
    cloud(health),
  ];
  return all.filter((l): l is Light => l !== null);
}

/** A light's one time for its line: the oldest of its devices' (null, never, beats any), undefined with no device. */
export function oldest(times: (string | null | undefined)[]): string | null | undefined {
  if (times.length === 0) return undefined;
  if (times.some((t) => !t)) return null;
  return (times as string[]).reduce((a, b) => (Date.parse(a) <= Date.parse(b) ? a : b));
}

export type Ago = { unit: "seconds" | "minutes" | "hours" | "days"; count: number };

const SECOND_MS = 1_000;
const MINUTE_MS = 60_000;
const HOUR_MS = 3_600_000;
const DAY_MS = 86_400_000;
const SECONDS: [Ago["unit"], number] = ["seconds", SECOND_MS];
const UNITS: [Ago["unit"], number][] = [
  ["days", DAY_MS],
  ["hours", HOUR_MS],
  ["minutes", MINUTE_MS],
];

/** How long before `now` the time `at` was, in its largest whole unit; both from the PC's clock, never the tablet's. */
export function ago(at: string, now: string): Ago | null {
  const ms = Date.parse(now) - Date.parse(at);
  if (!Number.isFinite(ms)) return null;
  const elapsed = Math.max(0, ms);
  const [unit, size] = UNITS.find(([, unitMs]) => elapsed >= unitMs) ?? SECONDS;
  return { unit, count: Math.floor(elapsed / size) };
}
