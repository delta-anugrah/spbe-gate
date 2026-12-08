"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { DataTable } from "@/components/data-table";
import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type LogEntry } from "@/lib/api";
import { todayWib } from "@/lib/clock";
import { useReasonText } from "@/lib/reasons";
import { useSwitches } from "@/lib/use-switches";
import { useTable } from "@/lib/use-table";

import { logColumns } from "./_parts/log-columns";
import { LOG_VALUE, LogRow, logText } from "./_parts/log-row";

/** The day's passes, asked again on reload(); a failure goes to onNotice. */
function useLogbook(day: string, onNotice: (text: string | null) => void) {
  const { errorText } = useReasonText();
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    edge
      .logbook(day)
      .then((list) => {
        if (!active) return;
        setEntries(list);
        onNotice(null);
      })
      .catch((e: unknown) => active && onNotice(errorText(e)));
    return () => {
      active = false;
    };
  }, [day, version, onNotice, errorText]);

  return { entries, reload: () => setVersion((n) => n + 1) };
}

/** Logbook: every pass through the gates on a day, in place of the manual logbook; each with its steps as the edge recorded them (gate_events). */
export default function LogbookPage() {
  const t = useTranslations("logbook");
  const [notice, setNotice] = useState<string | null>(null);
  const [day, setDay] = useState(() => todayWib());
  const { entries, reload } = useLogbook(day, setNotice);
  const columns = logColumns(useSwitches());
  const table = useTable(entries, {
    columns,
    label: (c) => t(`col.${c}`),
    value: LOG_VALUE,
    text: logText,
  });
  const passed = entries.filter((e) => e.outcome === "PASSED");
  const summary = {
    events: entries.length,
    entered: passed.filter((e) => e.direction === "IN").length,
    left: passed.filter((e) => e.direction === "OUT").length,
  };
  return (
    <Shell view="logbook" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <DataTable
        title={t("summary", summary)}
        table={table}
        empty={entries.length === 0 ? t("empty") : null}
        tools={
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
        }
      >
        {table.rows.map((e) => (
          <LogRow key={e.id} entry={e} columns={columns} onNotice={setNotice} />
        ))}
      </DataTable>
    </Shell>
  );
}
