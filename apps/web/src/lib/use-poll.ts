"use client";

import { type Dispatch, type SetStateAction, useEffect, useState } from "react";

/** `load` now and every `everyMs` while mounted (null: paused) and the page is visible (a hidden tab asks nothing; back in view it asks at once): the latest answer (null before it and after a failure) and a setter for one that came another way. */
export function usePoll<T>(
  load: (() => Promise<T>) | null,
  everyMs: number,
  keep = false, // a failed poll keeps the last answer: a WiFi blip must not unmount what the screen shows over it
): [T | null, Dispatch<SetStateAction<T | null>>] {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    if (!load) return;
    let active = true;
    const poll = (): void => {
      if (document.hidden) return;
      void load().then(
        (value) => active && setData(value),
        () => active && !keep && setData(null),
      );
    };
    poll();
    const id = setInterval(poll, everyMs);
    document.addEventListener("visibilitychange", poll);
    return () => {
      active = false;
      clearInterval(id);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [load, everyMs, keep]);
  return [data, setData];
}
