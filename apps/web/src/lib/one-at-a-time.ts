const STUCK_MS = 10_000; // an answer this late is not waited for any more

/** `load`, asked only when its last question is answered (or stuck for 10 s); null when it is not asked. */
export function oneAtATime<T>(load: () => Promise<T>): () => Promise<T> | null {
  let asked: number | null = null; // when the question still unanswered was asked
  return () => {
    const now = performance.now();
    if (asked !== null && now - asked < STUCK_MS) return null;
    asked = now;
    const answered = () => {
      if (asked === now) asked = null;
    };
    const reply = load();
    void reply.then(answered, answered);
    return reply;
  };
}
