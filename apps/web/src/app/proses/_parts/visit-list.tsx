"use client";

import { useTranslations } from "next-intl";

import type { Visit } from "@/lib/api";
import { timeOf } from "@/lib/format";

import { progressOf } from "./progress";

function VisitCard({
  v,
  chosen,
  onChoose,
}: {
  v: Visit;
  chosen: boolean;
  onChoose: (id: string) => void;
}) {
  const t = useTranslations("process");
  const flows = useTranslations("flow");
  const p = progressOf(v);
  const fill = v.flow === "RECEIVING" ? t("fillUnloading") : t("fillQc");
  return (
    <div className="vehicle">
      <span className="plate small">{v.plate}</span>
      <div className="who">
        <strong>{flows(v.flow)}</strong>
        <span className="meta">
          {t("visitLine", {
            company: v.company,
            document: v.document ?? t("noDocument"),
            time: timeOf(v.gate_in_at),
          })}
        </span>
        <div className="tags">
          <span className={`tag ${p.done ? "ok" : "warn"}`}>{t(`progress.${p.key}`)}</span>
        </div>
      </div>
      <div className="acts">
        <button
          className={chosen ? "primary" : undefined}
          aria-pressed={chosen}
          onClick={() => onChoose(v.id)}
        >
          {p.done ? t("view") : fill}
        </button>
      </div>
    </div>
  );
}

interface VisitListProps {
  visits: Visit[];
  chosen: string | null;
  onChoose: (id: string) => void;
  onReload: () => void;
}

/** The vehicles inside the SPBE, each with what is still to record. */
export function VisitList({ visits, chosen, onChoose, onReload }: VisitListProps) {
  const t = useTranslations("process");
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("inside")}</h2>
        <button onClick={onReload}>{t("reload")}</button>
      </div>
      {visits.length === 0 ? (
        <p className="muted">{t("none")}</p>
      ) : (
        <div className="crews">
          {visits.map((v) => (
            <VisitCard key={v.id} v={v} chosen={v.id === chosen} onChoose={onChoose} />
          ))}
        </div>
      )}
    </section>
  );
}
