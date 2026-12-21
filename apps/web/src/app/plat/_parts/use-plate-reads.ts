"use client";

import { useCallback, useState } from "react";

import { edge, type PlateCapture } from "@/lib/api";
import { usePoll } from "@/lib/use-poll";

const POLL_MS = 1000;
const READS_MAX = 50;

/** The last plate the source read, and the plates read since the page opened (the edge keeps only the last). */
export function usePlateReads(source: string | null) {
  const [reads, setReads] = useState<PlateCapture[]>([]);
  // The live view reads plates as it plays; ask every second for the last plate it read.
  const load = useCallback(async () => {
    if (!source) return null;
    const c = await edge.plateCapture(source);
    if (c) setReads((rs) => (rs[0]?.at === c.at ? rs : [c, ...rs].slice(0, READS_MAX)));
    return c;
  }, [source]);
  const [capture, setCapture] = usePoll(source ? load : null, POLL_MS);
  const clear = () => {
    setCapture(null);
    setReads([]);
  };
  return { capture, reads, clear };
}
