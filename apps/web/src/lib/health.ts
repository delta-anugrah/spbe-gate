// The status row's /api/health: io modules (all but sim) by id, rfid readers and anpr cameras by code.
export type Health = Partial<Record<"io" | "rfid" | "anpr", Record<string, boolean>>> & {
  db: boolean;
  cameras: Record<string, boolean>;
  outbox?: { pending: number; oldest_age_s: number | null } | null; // null before activation
  cloud_online?: boolean; // agen-lokasi reached the cloud lately (the web adds it, server/cloud.ts cloudOnline)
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
