"use client";

import { useState } from "react";

import { useReasonText } from "./reasons";

/** One action at a time on a list (busy: the row it runs on); what it did, or why not, goes to onNotice, then the list reloads. */
export function useBusy(reload: () => Promise<void>, onNotice: (text: string | null) => void) {
  const { errorText } = useReasonText();
  const [busy, setBusy] = useState<string | null>(null);

  async function act(
    id: string,
    run: () => Promise<unknown>,
    done: string,
    start: string | null = null,
  ) {
    setBusy(id);
    onNotice(start);
    try {
      await run();
      onNotice(done);
      await reload();
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return { busy, act };
}
