"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { edge, type LogEntry, type LogStep } from "@/lib/api";
import { NUM, SECONDS, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

import { useStepText } from "./step-text";

const TONE: Record<string, string> = { PASSED: "ok", REJECTED: "bad", ABANDONED: "warn" };

/** The visit a pass opened or closed: flow, company, document and, on the way out, the GR/GI. */
function VisitLine({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const flows = useTranslations("flow");
  const units = useTranslations("unit");
  const v = entry.visit;
  if (!v) return null;
  const tx = entry.direction === "OUT" ? v.transaction : null;
  const parts = [
    t("visitLine", {
      flow: flows(v.flow),
      company: v.company,
      document: v.document ?? t("noDocument"),
    }),
  ];
  if (v.crew) parts.push(v.crew);
  if (tx)
    parts.push(
      t("transaction", {
        kind: t(`kind.${tx.kind}`),
        qty: NUM.format(tx.qty),
        unit: units(tx.uom),
      }),
    );
  if (tx?.variance) parts.push(t("variance", { value: NUM.format(tx.variance) }));
  return <span className="meta">{parts.join(" · ")}</span>;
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

function Headline({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const types = useTranslations("vehicleType");
  const lane =
    entry.direction === "IN"
      ? t("laneIn", { lane: entry.lane })
      : t("laneOut", { lane: entry.lane });
  const where = [lane, entry.vehicle_type ? types(entry.vehicle_type) : null]
    .filter(Boolean)
    .join(" · ");
  return (
    <strong>
      {entry.plate ?? t("unknownVehicle")} <span className="muted">· {where}</span>
    </strong>
  );
}

function Tags({ entry }: { entry: LogEntry }) {
  const t = useTranslations("logbook");
  const { hold } = useReasonText();
  const outcome = entry.outcome ?? "AT_GATE";
  return (
    <div className="tags">
      <span className={`tag ${TONE[outcome] ?? "warn"}`}>{t(`outcome.${outcome}`)}</span>
      {entry.flags.map((f) => (
        <span key={f} className="tag warn">
          {hold(f)}
        </span>
      ))}
    </div>
  );
}

/** One pass through a gate: when, which vehicle and lane, how it ended, and its steps on demand. */
export function LogRow({
  entry,
  onNotice,
}: {
  entry: LogEntry;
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
    <div className="log">
      <b className="log-time">{timeOf(entry.started_at)}</b>
      <div className="who">
        <Headline entry={entry} />
        <VisitLine entry={entry} />
        <Tags entry={entry} />
        {steps && <Steps steps={steps} />}
      </div>
      <button aria-expanded={steps !== null} onClick={() => void toggle()}>
        {steps ? t("close") : t("steps")}
      </button>
    </div>
  );
}
