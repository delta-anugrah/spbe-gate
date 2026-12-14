"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { edge, type LogEntry, type LogStep } from "@/lib/api";
import { NUM, SECONDS, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

import type { LogColumn } from "./log-columns";
import { useStepText } from "./step-text";

export const LOG_VALUE: Record<LogColumn, (e: LogEntry) => string | number> = {
  time: (e) => e.started_at,
  plate: (e) => e.plate ?? "",
  lane: (e) => e.lane,
  company: (e) => e.visit?.company ?? "",
  document: (e) => e.visit?.document ?? "",
  crew: (e) => e.visit?.crew ?? "",
  transaction: (e) => e.visit?.transaction?.qty ?? -1,
  outcome: (e) => e.outcome ?? "AT_GATE",
};

export const logText = (e: LogEntry): string =>
  [e.plate, e.lane, e.visit?.company, e.visit?.document, e.visit?.crew].filter(Boolean).join(" ");

const DASH = "–";
const TONE: Record<string, string> = { PASSED: "ok", REJECTED: "bad", ABANDONED: "warn" };

/** On the way out: the GR/GI the pass closed, and its variance against the document. */
function Transaction({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const units = useTranslations("unit");
  const tx = entry.direction === "OUT" ? entry.visit?.transaction : null;
  if (!tx) return null;
  const parts = [
    t("transaction", { kind: t(`kind.${tx.kind}`), qty: NUM.format(tx.qty), unit: units(tx.uom) }),
  ];
  if (tx.variance) parts.push(t("variance", { value: NUM.format(tx.variance) }));
  return parts.join(" ");
}

/** The crew matched at the gate; a dash without one, and for a visit, that it had no registered crew. */
function Crew({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const v = entry.visit;
  if (v?.crew) return v.crew;
  return (
    <>
      {DASH} {v && <span className="muted no-crew">{t("noCrew")}</span>}
    </>
  );
}

function Steps({ steps }: { steps: LogStep[] }) {
  const stepText = useStepText();
  return (
    <ol className="log-steps">
      {steps.map((s, k) => (
        <li key={k}>
          <span className="muted">{SECONDS.format(new Date(s.ts))}</span> {stepText(s)}
        </li>
      ))}
    </ol>
  );
}

/** How the pass ended, and below it in small print the holds it met on the way. */
function Outcome({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const { hold } = useReasonText();
  const outcome = entry.outcome ?? "AT_GATE";
  return (
    <>
      <span className={`tag ${TONE[outcome] ?? "warn"}`}>{t(`outcome.${outcome}`)}</span>
      {entry.flags.length > 0 && (
        <div className="reasons">{entry.flags.map((f) => hold(f)).join(" · ")}</div>
      )}
    </>
  );
}

/** When, which vehicle and lane, the visit the pass opened or closed, and how it ended. */
function LogCells({ entry, columns }: { entry: LogEntry; columns: LogColumn[] }) {
  const t = useTranslations("logbook");
  const v = entry.visit;
  const lane = { lane: entry.lane };
  return (
    <>
      <td className="nowrap">
        <b>{timeOf(entry.started_at)}</b>
      </td>
      <td>
        {entry.plate ? (
          <span className="plate small">{entry.plate}</span>
        ) : (
          <span className="muted">{t("unknownVehicle")}</span>
        )}
      </td>
      <td className="nowrap">
        {entry.direction === "IN" ? t("laneIn", lane) : t("laneOut", lane)}
      </td>
      <td>{v?.company}</td>
      {columns.includes("document") && (
        <td className="nowrap">{v && (v.document ?? t("noDocument"))}</td>
      )}
      <td>
        <Crew entry={entry} />
      </td>
      {columns.includes("transaction") && (
        <td>
          <Transaction entry={entry} />
        </td>
      )}
      <td>
        <Outcome entry={entry} />
      </td>
    </>
  );
}

/** One pass through a gate as a table row; its steps in a row below, on demand. */
export function LogRow({
  entry,
  columns,
  onNotice,
}: {
  entry: LogEntry;
  columns: LogColumn[];
  onNotice: (text: string | null) => void;
}) {
  const t = useTranslations("logbook");
  const { errorText } = useReasonText();
  const [steps, setSteps] = useState<LogStep[] | null>(null);

  async function toggle() {
    if (steps) return setSteps(null);
    try {
      setSteps(await edge.logbookSteps(entry.id));
    } catch (e) {
      onNotice(errorText(e));
    }
  }

  return (
    <>
      <tr>
        <LogCells entry={entry} columns={columns} />
        <td className="actions">
          <button aria-expanded={steps !== null} onClick={() => void toggle()}>
            {steps ? t("close") : t("steps")}
          </button>
        </td>
      </tr>
      {steps && (
        <tr>
          <td colSpan={columns.length + 1}>
            <Steps steps={steps} />
          </td>
        </tr>
      )}
    </>
  );
}
