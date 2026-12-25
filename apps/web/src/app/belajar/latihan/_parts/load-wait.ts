import { find } from "./sight";

const LOADING = ".memuat"; // the page is still fetching what it shows
const LOAD_MS = 30_000; // the longest the lesson waits for that

/** Holds the lesson back while its screen loads: nothing of it is drawn over a loading state, not even the shade (Abel 2026-12-25). */
export class LoadWait {
  private from: number | null = null;

  constructor(private readonly layer: HTMLElement | null) {}

  /** Whether to hold on at `now`. */
  holds(now: number): boolean {
    if (find(LOADING) === null && find("main") !== null) this.from = null;
    else this.from ??= now;
    const wait = this.from !== null && now - this.from < LOAD_MS;
    if (this.layer) this.layer.style.visibility = wait ? "hidden" : "";
    return wait;
  }
}
