"use client";

import { useEffect, useState } from "react";

import { edge, type Me } from "./api";
import type { GateSwitches } from "./gate-settings";

/** The signed-in staff as /me gives them; null until known (or when it fails: the page's own load reports that). */
export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    let active = true;
    edge
      .me()
      .then((m) => active && setMe(m))
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);
  return me;
}

/** The site's time zone (sites.timezone), which date fields count whole days in; null until known or before activation. */
export function useSiteZone(): string | null {
  return useMe()?.site?.timezone ?? null;
}

/** The Setelan Gate switches; null until known, so a switched column stays hidden meanwhile. */
export function useSwitches(): GateSwitches | null {
  return useMe()?.switches ?? null;
}
