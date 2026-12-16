"use client";

import { useEffect, useState } from "react";

import { edge, type Me } from "./api";
import type { GateSwitches } from "./gate-settings";

// The last /me of this page load, so the menu never blanks between pages; forgetMe() clears it on sign-out.
let lastMe: Me | null = null;
let pending: Promise<Me> | null = null;

/** /me once however many components ask at the same moment; the answer becomes the cached one. */
export function loadMe(): Promise<Me> {
  pending ??= edge
    .me()
    .then((me) => {
      lastMe = me;
      return me;
    })
    .finally(() => {
      pending = null;
    });
  return pending;
}

/** Drop the cached staff (on sign-out), so nobody else's name or menu shows next. */
export function forgetMe(): void {
  lastMe = null;
}

/** The signed-in staff as /me gives them: the cached one at once, refreshed on mount; null until known (or when it fails: the page's own load reports that). */
export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(lastMe);
  useEffect(() => {
    let active = true;
    loadMe()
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
