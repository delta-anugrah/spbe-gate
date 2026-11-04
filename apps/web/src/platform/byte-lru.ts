// managed by project-template: change it upstream
import "server-only";

export interface ByteLru<T> {
  get(key: string): T | undefined;
  /** Stores a value of `bytes` size; a value bigger than the whole cache is not stored. */
  set(key: string, value: T, bytes: number): void;
}

interface Entry<T> {
  value: T;
  bytes: number;
}

/** A least-recently-used cache bounded by the total size of its values, not by their count. */
export function createByteLru<T>(maxBytes: number): ByteLru<T> {
  const entries = new Map<string, Entry<T>>();
  let total = 0;

  function drop(key: string): void {
    total -= entries.get(key)?.bytes ?? 0;
    entries.delete(key);
  }

  return {
    get(key) {
      const entry = entries.get(key);
      if (!entry) return undefined;
      entries.delete(key);
      entries.set(key, entry);
      return entry.value;
    },
    set(key, value, bytes) {
      drop(key);
      if (bytes > maxBytes) return;
      entries.set(key, { value, bytes });
      total += bytes;
      for (const oldest of entries.keys()) {
        if (total <= maxBytes) break;
        drop(oldest);
      }
    },
  };
}
