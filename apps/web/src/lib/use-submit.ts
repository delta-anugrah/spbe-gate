"use client";

import { useRef, useState } from "react";

/** A form's save: `saving` while `work` runs, a failure handed to onError; a second submit meanwhile is dropped. */
export function useSubmit(onError: (e: unknown) => void) {
  const [saving, setSaving] = useState(false);
  const busy = useRef(false); // two quick clicks land before the disabled button is drawn

  async function submit(work: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setSaving(true);
    try {
      await work();
    } catch (e) {
      onError(e);
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return { saving, submit };
}
