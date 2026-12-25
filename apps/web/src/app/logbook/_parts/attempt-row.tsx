"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { shownFlags } from "@/lib/flags";
import { timeOf } from "@/lib/format";
import type { LogAttempt } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

import { ATTEMPT_COLUMNS } from "./log-columns";
import type { Shown } from "./steps-dialog";
import { ATTEMPT_VALUE, attemptText } from "./visit";
import { rowOpen } from "@/lib/row-open";
import { RowButtons } from "./row-buttons";

const TONE: Record<string, string> = { PASSED: "ok", REJECTED: "bad", ABANDONED: "warn" };

/** How the pass ended, and below it in small print the holds it met on the way. */
function Outcome({ attempt }: { attempt: LogAttempt }) {
  const t = useTranslations("logbook");
  const { hold } = useReasonText();
  const outcome = attempt.outcome ?? "AT_GATE";
  const flags = shownFlags(attempt.flags);
  return (
    <>
      <span className={`tag ${TONE[outcome] ?? "warn"}`}>{t(`outcome.${outcome}`)}</span>
      {flags.length > 0 && <div className="reasons">{flags.map((f) => hold(f)).join(" · ")}</div>}
    </>
  );
}

/** A pass that became no visit as a table row: when, which vehicle and lane, how it ended. */
function AttemptRow({
  attempt,
  onSteps,
  onDelete,
}: {
  attempt: LogAttempt;
  onSteps: () => void;
  onDelete?: () => void; // absent: not a Developer
}) {
  const t = useTranslations("logbook");
  const lane = { lane: attempt.lane };
  return (
    <tr {...rowOpen(onSteps)}>
      <td className="nowrap">
        <b>{timeOf(attempt.started_at)}</b>
      </td>
      <td>
        {attempt.plate ? (
          <span className="plate small">{attempt.plate}</span>
        ) : (
          <span className="muted">{t("unknownVehicle")}</span>
        )}
      </td>
      <td className="nowrap">
        {attempt.direction === "IN" ? t("laneIn", lane) : t("laneOut", lane)}
      </td>
      <td>
        <Outcome attempt={attempt} />
      </td>
      <RowButtons onSteps={onSteps} onDelete={onDelete} />
    </tr>
  );
}

/** The passes that became no visit, apart from the visits: turned away, backed out, still at the gate. */
export function AttemptTable({
  attempts,
  onSteps,
  onDelete,
}: {
  attempts: LogAttempt[];
  onSteps: (shown: Shown) => void;
  onDelete?: (a: LogAttempt) => void;
}) {
  const t = useTranslations("logbook");
  const table = useTable(attempts, {
    columns: ATTEMPT_COLUMNS,
    label: (c) => t(`col.${c}`),
    value: ATTEMPT_VALUE,
    text: attemptText,
  });
  const steps = (a: LogAttempt) =>
    onSteps({
      title: t("stepsOf", { plate: a.plate ?? t("unknownVehicle") }),
      passes: [
        {
          label: t(a.direction === "IN" ? "laneIn" : "laneOut", { lane: a.lane }),
          attempt: a.id,
          lane: a.lane,
        },
      ],
    });
  return (
    <DataTable
      title={t("attemptsTitle")}
      count={t("attemptsCount", { count: attempts.length })}
      table={table}
      empty={attempts.length === 0 ? t("attemptsEmpty") : null}
    >
      {table.rows.map((a) => (
        <AttemptRow
          key={a.id}
          attempt={a}
          onSteps={() => steps(a)}
          onDelete={onDelete && (() => onDelete(a))}
        />
      ))}
    </DataTable>
  );
}
