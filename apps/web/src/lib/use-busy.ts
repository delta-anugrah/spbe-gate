"use client";

import { useState } from "react";

import { useReasonText } from "./reasons";
import { type NoticeText, info, ok } from "@/components/notice";

/** One action at a time on a list (busy: the row it runs on); what it did, or why not, goes to onNotice, then the list reloads. */
export function useBusy(reload: () => Promise<void>, onNotice: (text: NoticeText) => void) {
  const { errorNotice } = useReasonText();
  const [busy, setBusy] = useState<string | null>(null);

  async function act(
    id: string,
    run: () => Promise<unknown>,
    done: string,
    start: string | null = null,
  ) {
    setBusy(id);
    onNotice(start === null ? null : info(start));
    try {
      await run();
      onNotice(ok(done));
      await reload();
    } catch (e) {
      onNotice(errorNotice(e));
    } finally {
      setBusy(null);
    }
  }

  return { busy, act };
}
