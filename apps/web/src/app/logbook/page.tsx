"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge } from "@/lib/api";
import { todayWib } from "@/lib/clock";
import { LOG_ORDERS, type Logbook, type LogOrder } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";

import { AttemptTable } from "./_parts/attempt-row";
import { useLogDelete } from "./_parts/log-delete";
import { PressTable } from "./_parts/press-row";
import { type Shown, StepsDialog } from "./_parts/steps-dialog";
import { VisitTable } from "./_parts/visit-row";
import { DateInput, Select } from "@/components/inputs";

const EMPTY: Logbook = { visits: [], attempts: [], presses: [] };

/** The day's visits and passes in `order`, asked again on reload(); a failure goes to onNotice, which the page clears (a delete's own notice outlives its reload). */
function useLogbook(day: string, order: LogOrder, onNotice: (text: NoticeText) => void) {
  const { errorNotice } = useReasonText();
  const [book, setBook] = useState<Logbook>(EMPTY);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    edge
      .logbook(day, order)
      .then((b) => {
        if (active) setBook(b);
      })
      .catch((e: unknown) => active && onNotice(errorNotice(e)));
    return () => {
      active = false;
    };
  }, [day, order, version, onNotice, errorNotice]);

  const reload = useCallback(() => setVersion((n) => n + 1), []);
  return { book, reload };
}

function Reload({ onClick }: { onClick: () => void }) {
  const t = useTranslations("logbook");
  return (
    <button onClick={onClick}>
      <ButtonIcon name="refresh" />
      {t("reload")}
    </button>
  );
}

/** Logbook: one row per visit on a day, in place of the manual logbook, and apart the passes that became no visit; each with its steps as the edge recorded them (gate_events). */
export default function LogbookPage() {
  const t = useTranslations("logbook");
  const [notice, setNotice] = useState<NoticeText>(null);
  const [day, setDay] = useState(() => todayWib());
  const [shown, setShown] = useState<Shown | null>(null);
  const close = useCallback(() => setShown(null), []);
  const [order, setOrder] = useState<LogOrder>("newest");
  const { book, reload } = useLogbook(day, order, setNotice);
  const removal = useLogDelete(reload, setNotice);
  const asked = (change: () => void) => {
    setNotice(null);
    change();
  };
  const tools = (
    <>
      <DateInput
        name="day"
        aria-label={t("day")}
        value={day}
        onValue={(v) => asked(() => setDay(v))}
        required
      />
      <Select
        name="order"
        aria-label={t("order")}
        value={order}
        onValue={(v) => asked(() => setOrder(v as LogOrder))}
      >
        {LOG_ORDERS.map((o) => (
          <option key={o} value={o}>
            {t(`orderLabel.${o}`)}
          </option>
        ))}
      </Select>
      <Reload onClick={() => asked(reload)} />
    </>
  );
  return (
    <Shell view="logbook" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <VisitTable visits={book.visits} tools={tools} onSteps={setShown} onDelete={removal.visit} />
      <AttemptTable attempts={book.attempts} onSteps={setShown} onDelete={removal.pass} />
      <PressTable presses={book.presses} />
      {shown && <StepsDialog shown={shown} onNotice={setNotice} onClose={close} />}
      {removal.modal}
    </Shell>
  );
}
