"use client";

import { type Dispatch, type SetStateAction, useEffect, useState } from "react";

/** `load` now and every `everyMs` while mounted (null: paused): the latest answer (null before it and after a failure) and a setter for one that came another way. */
export function usePoll<T>(
  load: (() => Promise<T>) | null,
  everyMs: number,
): [T | null, Dispatch<SetStateAction<T | null>>] {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    if (!load) return;
    let active = true;
    const poll = (): void => {
      void load().then(
        (value) => active && setData(value),
        () => active && setData(null),
      );
    };
    poll();
    const id = setInterval(poll, everyMs);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [load, everyMs]);
  return [data, setData];
}
