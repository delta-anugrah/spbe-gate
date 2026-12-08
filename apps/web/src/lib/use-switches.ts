"use client";

import { useEffect, useState } from "react";

import { edge } from "./api";
import type { GateSwitches } from "./gate-settings";

/** The Setelan Gate switches as /me gives them; null until known, so a switched column stays hidden meanwhile. */
export function useSwitches(): GateSwitches | null {
  const [switches, setSwitches] = useState<GateSwitches | null>(null);
  useEffect(() => {
    let active = true;
    edge
      .me()
      .then((me) => active && setSwitches(me.switches))
      .catch(() => undefined); // the page's own load reports a failure
    return () => {
      active = false;
    };
  }, []);
  return switches;
}
