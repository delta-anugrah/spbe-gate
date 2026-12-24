"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { DataTable } from "@/components/data-table";
import { browserClock } from "@/lib/clock";
import { NUM, timeOf } from "@/lib/format";
import type { LogVisit } from "@/lib/logbook";
import { useSwitches } from "@/lib/use-switches";
import { useTable } from "@/lib/use-table";

import { type VisitColumn, visitColumns } from "./log-columns";
import type { Pass, Shown } from "./steps-dialog";
import {
  durationMinutes,
  STATUS_TONE,
  visitStatus,
  visitSummary,
  visitText,
  visitValue,
} from "./visit";
import { rowOpen } from "@/lib/row-open";
import { RowButtons } from "./row-buttons";

const DASH = "-";
const HOUR_MIN = 60;

/** The GR/GI the visit closed, and its variance against the document. */
function Transaction({ visit }: { visit: LogVisit }) {
  const t = useTranslations("logbook");
  const units = useTranslations("unit");
  const tx = visit.transaction;
  if (!tx) return DASH;
  const parts = [
    t("transaction", { kind: t(`kind.${tx.kind}`), qty: NUM.format(tx.qty), unit: units(tx.uom) }),
  ];
  if (tx.variance) parts.push(t("variance", { value: NUM.format(tx.variance) }));
  return parts.join(" ");
}

/** The crew matched at the gate, or a dash and that the visit had no registered crew. */
function Crew({ visit }: { visit: LogVisit }) {
  const t = useTranslations("logbook");
  if (visit.crew) return visit.crew;
  return (
    <>
      {DASH} <span className="muted no-crew">{t("noCrew")}</span>
    </>
  );
}

function Duration({ visit, now }: { visit: LogVisit; now: Date }) {
  const t = useTranslations("logbook");
  const min = durationMinutes(visit, now);
  return min < HOUR_MIN
    ? t("minutes", { m: min })
    : t("hours", { h: Math.floor(min / HOUR_MIN), m: min % HOUR_MIN });
}

/** Where the visit is, and whether a gate keeper let it through a HOLD. */
function Status({ visit }: { visit: LogVisit }) {
  const t = useTranslations("logbook");
  const status = visitStatus(visit);
  return (
    <div className="tags">
      <span className={`tag ${STATUS_TONE[status]}`}>{t(`status.${status}`)}</span>
      {visit.manual && <span className="tag warn">{t("manual")}</span>}
    </div>
  );
}

/** One visit as a table row: the vehicle, its crew, in and out, how long, where it is now. */
function VisitRow({
  visit,
  columns,
  now,
  onSteps,
  onDelete,
}: {
  visit: LogVisit;
  columns: VisitColumn[];
  now: Date;
  onSteps: () => void;
  onDelete?: () => void; // absent: not a Developer
}) {
  const t = useTranslations("logbook");
  return (
    <tr {...rowOpen(onSteps)}>
      <td>
        <span className="plate small">{visit.plate}</span>
      </td>
      <td>{visit.company || DASH}</td>
      {columns.includes("document") && (
        <td className="nowrap">{visit.document ?? t("noDocument")}</td>
      )}
      <td>
        <Crew visit={visit} />
      </td>
      <td className="nowrap">
        <b>{timeOf(visit.gate_in_at)}</b>
      </td>
      <td className="nowrap">{visit.gate_out_at ? timeOf(visit.gate_out_at) : DASH}</td>
      <td className="nowrap">
        <Duration visit={visit} now={now} />
      </td>
      {columns.includes("transaction") && (
        <td>
          <Transaction visit={visit} />
        </td>
      )}
      <td>
        <Status visit={visit} />
      </td>
      <RowButtons onSteps={onSteps} onDelete={onDelete} />
    </tr>
  );
}

/** What Riwayat opens for a visit: its pass in and, once it left, its pass out. */
function useShown(): (v: LogVisit) => Shown {
  const t = useTranslations("logbook");
  return (v) => {
    const passes: Pass[] = [
      {
        label: t("laneIn", { lane: v.lane_in ?? DASH }),
        attempt: v.in_attempt_id,
        lane: v.lane_in,
      },
    ];
    if (v.out_attempt_id)
      passes.push({
        label: t("laneOut", { lane: v.lane_out ?? DASH }),
        attempt: v.out_attempt_id,
        lane: v.lane_out,
      });
    return { title: t("stepsOf", { plate: v.plate }), passes };
  };
}

/** The day's visits, one row each, with the day picker and reload in its head. */
export function VisitTable({
  visits,
  tools,
  onSteps,
  onDelete,
}: {
  visits: LogVisit[];
  tools: ReactNode;
  onSteps: (shown: Shown) => void;
  onDelete?: (v: LogVisit) => void;
}) {
  const t = useTranslations("logbook");
  const now = browserClock.now(); // the duration of a visit inside, as of this render
  const columns = visitColumns(useSwitches());
  const shownOf = useShown();
  const table = useTable(visits, {
    columns,
    label: (c) => t(`col.${c}`),
    value: visitValue(now),
    text: visitText,
  });
  return (
    <DataTable
      title={t("summary", visitSummary(visits))}
      table={table}
      empty={visits.length === 0 ? t("empty") : null}
      tools={tools}
    >
      {table.rows.map((v) => (
        <VisitRow
          key={v.id}
          visit={v}
          columns={columns}
          now={now}
          onSteps={() => onSteps(shownOf(v))}
          onDelete={onDelete && (() => onDelete(v))}
        />
      ))}
    </DataTable>
  );
}
