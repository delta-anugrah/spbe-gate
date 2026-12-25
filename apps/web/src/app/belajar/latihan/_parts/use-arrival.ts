"use client";

import { useEffect } from "react";

import type { Lane, LaneInfo, LaneState } from "@/lib/api";
import { API } from "@/lib/call";
import { arrival } from "@/lib/learn/arrival";

const LOOK_MS = 2000;
const UNAUTHORIZED = 401;
const FORBIDDEN = 403;

/** The real lanes, read straight from the edge: lib/call.ts answers the practice's own while this page is open. */
async function realLanes(): Promise<{ lane: string; state: LaneState }[] | null> {
  const lanes = await fetch(`${API}/lanes`);
  if (lanes.status === UNAUTHORIZED || lanes.status === FORBIDDEN) return null;
  if (!lanes.ok) return []; // a 502 while the edge restarts: look again
  const all = ((await lanes.json()) as LaneInfo[]).map(async ({ id }) => {
    const res = await fetch(`${API}/lanes/${encodeURIComponent(id)}`);
    return res.ok ? ((await res.json()) as Lane) : null;
  });
  return (await Promise.all(all)).filter((l) => l !== null);
}

/** Calls `onTruck` once a real truck comes to an empty lane; a role that may not see the lanes is not told. */
export function useArrival(onTruck: () => void): void {
  useEffect(() => {
    let empty = new Set<string>();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let left = false;
    const look = async (): Promise<void> => {
      const lanes = await realLanes().catch(() => []); // the edge is down for a moment: look again
      if (left || lanes === null) return;
      const now = arrival(empty, lanes);
      empty = now.empty;
      if (now.came) onTruck();
      else timer = setTimeout(() => void look(), LOOK_MS);
    };
    void look();
    return () => {
      left = true;
      clearTimeout(timer);
    };
  }, [onTruck]);
}
