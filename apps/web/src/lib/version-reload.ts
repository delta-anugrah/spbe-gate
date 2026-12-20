"use client";

import { useEffect } from "react";

import { browserClock } from "./clock";

const IDLE_MS = 60_000; // no touch or key this long: nobody is mid-way through a form
const CHECK_MS = 5_000;
const nowMs = () => browserClock.now().getTime();
const KEY = "spbe-reloaded-for"; // a release this tab already reloaded for: never a reload loop

const bare = (v: string): string => v.trim().replace(/^v/, "");

/** Whether the tablet runs an older page than the release the PC now runs (the edge's `versi`), and has not reloaded for it yet. */
export function shouldReload(
  running: string | null | undefined,
  page: string,
  reloadedFor: string | null,
): boolean {
  if (!running || !page) return false; // a dev checkout or an older edge: nothing to compare
  return bare(running) !== bare(page) && reloadedFor !== bare(running);
}

let lastInput = nowMs();
const touched = () => {
  lastInput = nowMs();
};

/** After a site PC update the page reloads itself on an idle screen: no input for a minute and no field in use. */
export function useReloadOnNewVersion(running: string | null | undefined): void {
  useEffect(() => {
    window.addEventListener("pointerdown", touched);
    window.addEventListener("keydown", touched);
    return () => {
      window.removeEventListener("pointerdown", touched);
      window.removeEventListener("keydown", touched);
    };
  }, []);
  useEffect(() => {
    const page = document.documentElement.dataset.version ?? "";
    if (!shouldReload(running, page, sessionStorage.getItem(KEY))) return;
    const id = setInterval(() => {
      const typing = document.activeElement?.matches("input, textarea, select") ?? false;
      if (typing || nowMs() - lastInput < IDLE_MS || !running) return;
      sessionStorage.setItem(KEY, bare(running));
      window.location.reload();
    }, CHECK_MS);
    return () => clearInterval(id);
  }, [running]);
}
