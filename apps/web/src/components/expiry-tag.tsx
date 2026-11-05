import { todayWib } from "@/lib/clock";
import { DAY } from "@/lib/format";

interface ExpiryTagProps {
  until: string | null; // YYYY-MM-DD, the last valid day (WIB)
  missing: string;
  valid: (day: string) => string;
  expired: (day: string) => string;
}

/** A date the gate checks (KIR, SIM), read as the gate reads it: held once today (WIB) is past it. */
export function ExpiryTag({ until, missing, valid, expired }: ExpiryTagProps) {
  if (until === null) return <span className="tag warn">{missing}</span>;
  const day = DAY.format(new Date(until));
  if (until < todayWib()) return <span className="tag bad">{expired(day)}</span>;
  return <span className="tag ok">{valid(day)}</span>;
}
