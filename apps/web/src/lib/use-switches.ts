"use client";

import { useEffect, useState } from "react";

import { edge, type Me } from "./api";
import type { GateSwitches } from "./gate-settings";

// The last /me of this page load: a page opened by a client-side link starts from it, so the
// shell's menu and site code never blank between pages. Signing out loads /login afresh, which
// drops it; forgetMe() clears it before that anyway.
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

/** The Setelan Gate switches; null until known, so a switched column stays hidden meanwhile. */
export function useSwitches(): GateSwitches | null {
  return useMe()?.switches ?? null;
}
