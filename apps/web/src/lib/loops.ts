// The Perangkat page's tab Loop: what a lane's loop looks like, and its changes between polls (edge GET /io/loops).

import type { LoopView } from "./barrier";

export type Look = "occupied" | "clear" | "unreadable" | "none" | "waiting";
export type Change = { lane: string; look: Look; at: string };
export type Seen = Map<string, { look: Look; since: string | null }>;

export function lookOf(l: LoopView): Look {
  if (!l.sensor) return "none";
  if (l.unreadable) return "unreadable";
  return l.state ?? "waiting";
}

/** The lanes whose look or loop moved since the last poll, each dated: a loop change by the edge's `since`, a read failure or recovery when this tab saw it. */
export function changesIn(rows: LoopView[], seen: Seen, now: string): Change[] {
  const fresh: Change[] = [];
  for (const l of rows.filter((r) => r.sensor)) {
    const look = lookOf(l);
    const before = seen.get(l.lane);
    if (before?.look === look && before.since === l.since) continue;
    seen.set(l.lane, { look, since: l.since });
    const loopMoved = l.since !== null && l.since !== before?.since && look !== "unreadable";
    fresh.push({ lane: l.lane, look, at: loopMoved && l.since ? l.since : now });
  }
  return fresh;
}
