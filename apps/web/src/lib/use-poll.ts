"use client";

import { type Dispatch, type SetStateAction, useEffect, useState } from "react";

import { oneAtATime } from "./one-at-a-time";
import { PRACTICE_POLL_MS, practising } from "./practice/switch";

/** `load` now and every `everyMs` while mounted (null: paused) and the page is visible (a hidden tab asks nothing; back in view it asks at once; never a second question while the last is unanswered, which on a slow line filled the browser's connections and held a menu click for 10 s, Abel 2026-12-24): the latest answer (null before it and after a failure, unless `keep`), a setter for one that came another way, and whether the last poll failed. */
export function usePoll<T>(
  load: (() => Promise<T>) | null,
  everyMs: number,
  keep = false, // a failed poll keeps the last answer: a WiFi blip must not unmount what the screen shows over it
): [T | null, Dispatch<SetStateAction<T | null>>, boolean] {
  const [data, setData] = useState<T | null>(null);
  const [stale, setStale] = useState(false); // the last poll failed: what is shown may be old
  useEffect(() => {
    if (!load) return;
    let active = true;
    const ask = oneAtATime(load);
    const poll = (): void => {
      if (document.hidden) return;
      void ask()?.then(
        (value) => {
          if (!active) return;
          setData(value);
          setStale(false);
        },
        () => {
          if (!active) return;
          setStale(true);
          if (!keep) setData(null);
        },
      );
    };
    poll();
    const id = setInterval(poll, practising() ? Math.min(everyMs, PRACTICE_POLL_MS) : everyMs);
    document.addEventListener("visibilitychange", poll);
    return () => {
      active = false;
      clearInterval(id);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [load, everyMs, keep]);
  return [data, setData, stale];
}
