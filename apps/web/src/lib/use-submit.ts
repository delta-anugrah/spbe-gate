"use client";

import { useState } from "react";

/** A form's save: `saving` while `work` runs, a failure handed to onError. */
export function useSubmit(onError: (e: unknown) => void) {
  const [saving, setSaving] = useState(false);

  async function submit(work: () => Promise<void>) {
    setSaving(true);
    try {
      await work();
    } catch (e) {
      onError(e);
    } finally {
      setSaving(false);
    }
  }

  return { saving, submit };
}
