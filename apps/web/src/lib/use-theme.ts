"use client";

import { useSyncExternalStore } from "react";

import { THEME_COOKIE, type Theme, themeOf } from "./theme";

const EVENT = "theme-change";
const COOKIE_AGE_S = 31_536_000; // a year
const DARK_QUERY = "(prefers-color-scheme: dark)";

const picked = (): Theme => themeOf(document.documentElement.dataset.theme);
const systemDark = (): boolean => window.matchMedia(DARK_QUERY).matches;

function onPick(changed: () => void): () => void {
  window.addEventListener(EVENT, changed);
  return () => window.removeEventListener(EVENT, changed);
}

function onSystem(changed: () => void): () => void {
  const query = window.matchMedia(DARK_QUERY);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
}

/** The scheme picked on this device, whether the page shows dark now, and a new pick (kept in a cookie). */
export function useTheme(): { theme: Theme; dark: boolean; pick: (theme: Theme) => void } {
  const theme = useSyncExternalStore(onPick, picked, (): Theme => "system");
  const system = useSyncExternalStore(onSystem, systemDark, () => false);
  const pick = (next: Theme): void => {
    const root = document.documentElement;
    if (next === "system") delete root.dataset.theme;
    else root.dataset.theme = next;
    document.cookie = `${THEME_COOKIE}=${next}; path=/; max-age=${COOKIE_AGE_S}; samesite=lax`;
    window.dispatchEvent(new Event(EVENT));
  };
  return { theme, dark: theme === "dark" || (theme === "system" && system), pick };
}
