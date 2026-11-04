// managed by project-template: change it upstream
import "server-only";

export interface Limiter {
  allow(key: string): boolean;
}

export interface RateLimiterOptions {
  limit: number;
  windowMs: number;
  clock: { now(): Date };
  /** The most keys held at once; the oldest is forgotten first, so memory stays bounded. */
  maxKeys?: number;
}

const DEFAULT_MAX_KEYS = 10_000;

interface Window {
  startedAt: number;
  count: number;
}

/** A fixed-window counter per key, kept in this process's memory. */
export function createRateLimiter(options: RateLimiterOptions): Limiter {
  const { limit, windowMs, clock, maxKeys = DEFAULT_MAX_KEYS } = options;
  const windows = new Map<string, Window>();

  function startWindow(key: string, now: number): void {
    windows.delete(key);
    if (windows.size >= maxKeys) {
      const oldest = windows.keys().next();
      if (!oldest.done) windows.delete(oldest.value);
    }
    windows.set(key, { startedAt: now, count: 1 });
  }

  return {
    allow(key) {
      const now = clock.now().getTime();
      const current = windows.get(key);
      if (!current || now - current.startedAt >= windowMs) {
        startWindow(key, now);
        return true;
      }
      if (current.count >= limit) return false;
      current.count += 1;
      return true;
    },
  };
}
