import "server-only";

export interface FailureLimit {
  /** True once `limit` failures fell inside the current window for this key. */
  blocked(key: string): boolean;
  fail(key: string): void;
  /** Takes back one failure, for an attempt counted up front that turned out right. */
  forgive(key: string): void;
  clear(key: string): void;
}

interface Options {
  limit: number;
  windowMs: number;
  clock: { now(): Date };
  maxKeys?: number;
}

const DEFAULT_MAX_KEYS = 10_000;

/** A fixed-window count of failures per key, in this process's memory; successes cost nothing. */
export function createFailureLimit(options: Options): FailureLimit {
  const { limit, windowMs, clock, maxKeys = DEFAULT_MAX_KEYS } = options;
  const windows = new Map<string, { startedAt: number; count: number }>();

  function current(key: string): { startedAt: number; count: number } | undefined {
    const window = windows.get(key);
    if (window && clock.now().getTime() - window.startedAt >= windowMs) {
      windows.delete(key);
      return undefined;
    }
    return window;
  }

  return {
    blocked: (key) => (current(key)?.count ?? 0) >= limit,
    fail(key) {
      const window = current(key);
      if (window) {
        window.count += 1;
        return;
      }
      if (windows.size >= maxKeys) {
        const oldest = windows.keys().next();
        if (!oldest.done) windows.delete(oldest.value);
      }
      windows.set(key, { startedAt: clock.now().getTime(), count: 1 });
    },
    forgive(key) {
      const window = current(key);
      if (window && window.count > 0) window.count -= 1;
    },
    clear: (key) => void windows.delete(key),
  };
}
