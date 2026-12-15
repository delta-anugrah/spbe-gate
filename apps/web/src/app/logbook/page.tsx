"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge } from "@/lib/api";
import { todayWib } from "@/lib/clock";
import type { Logbook } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";

import { AttemptTable } from "./_parts/attempt-row";
import { type Shown, StepsDialog } from "./_parts/steps-dialog";
import { VisitTable } from "./_parts/visit-row";

const EMPTY: Logbook = { visits: [], attempts: [] };

/** The day's visits and passes, asked again on reload(); a failure goes to onNotice. */
function useLogbook(day: string, onNotice: (text: string | null) => void) {
  const { errorText } = useReasonText();
  const [book, setBook] = useState<Logbook>(EMPTY);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    edge
      .logbook(day)
      .then((b) => {
        if (!active) return;
        setBook(b);
        onNotice(null);
      })
      .catch((e: unknown) => active && onNotice(errorText(e)));
    return () => {
      active = false;
    };
  }, [day, version, onNotice, errorText]);

  return { book, reload: () => setVersion((n) => n + 1) };
}

/** Logbook: one row per visit on a day, in place of the manual logbook, and apart the passes that became no visit; each with its steps as the edge recorded them (gate_events). */
export default function LogbookPage() {
  const t = useTranslations("logbook");
  const [notice, setNotice] = useState<string | null>(null);
  const [day, setDay] = useState(() => todayWib());
  const [shown, setShown] = useState<Shown | null>(null);
  const close = useCallback(() => setShown(null), []);
  const { book, reload } = useLogbook(day, setNotice);
  const tools = (
    <>
      <input
        type="date"
        name="day"
        aria-label={t("day")}
        value={day}
        onChange={(e) => setDay(e.target.value)}
      />
      <button onClick={reload}>{t("reload")}</button>
    </>
  );
  return (
    <Shell view="logbook" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <VisitTable visits={book.visits} tools={tools} onSteps={setShown} />
      <AttemptTable attempts={book.attempts} onSteps={setShown} />
      {shown && <StepsDialog shown={shown} onNotice={setNotice} onClose={close} />}
    </Shell>
  );
}
