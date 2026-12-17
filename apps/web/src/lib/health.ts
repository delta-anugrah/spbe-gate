// The status row's /api/health: io modules (all but sim) by id, rfid readers and anpr cameras by code.
export type Health = Partial<Record<"io" | "rfid" | "anpr", Record<string, boolean>>> & {
  db: boolean;
  cameras: Record<string, boolean>;
  outbox?: { pending: number; oldest_age_s: number | null } | null; // null before activation
};
