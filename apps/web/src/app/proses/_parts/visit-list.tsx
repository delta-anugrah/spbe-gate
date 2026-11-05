"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import type { Visit } from "@/lib/api";
import { timeOf } from "@/lib/format";

import { progressOf } from "./progress";

const COLUMNS = ["plate", "flow", "company", "document", "inAt", "status"] as const;

function VisitRow({ v, onChoose }: { v: Visit; onChoose: (id: string) => void }) {
  const t = useTranslations("process");
  const flows = useTranslations("flow");
  const p = progressOf(v);
  const fill = v.flow === "RECEIVING" ? t("fillUnloading") : t("fillQc");
  return (
    <tr>
      <td>
        <span className="plate small">{v.plate}</span>
      </td>
      <td>{flows(v.flow)}</td>
      <td>{v.company}</td>
      <td className="nowrap">{v.document ?? t("noDocument")}</td>
      <td className="nowrap">{timeOf(v.gate_in_at)}</td>
      <td>
        <span className={`tag ${p.done ? "ok" : "warn"}`}>{t(`progress.${p.key}`)}</span>
      </td>
      <td>
        <div className="acts">
          <button onClick={() => onChoose(v.id)}>{p.done ? t("view") : fill}</button>
        </div>
      </td>
    </tr>
  );
}

interface VisitListProps {
  visits: Visit[];
  onChoose: (id: string) => void;
  onReload: () => void;
}

/** The vehicles inside the SPBE, each with what is still to record. */
export function VisitList({ visits, onChoose, onReload }: VisitListProps) {
  const t = useTranslations("process");
  return (
    <DataTable
      title={t("inside")}
      count={t("count", { count: visits.length })}
      columns={COLUMNS.map((c) => t(`col.${c}`))}
      empty={visits.length === 0 ? t("none") : null}
      tools={<button onClick={onReload}>{t("reload")}</button>}
    >
      {visits.map((v) => (
        <VisitRow key={v.id} v={v} onChoose={onChoose} />
      ))}
    </DataTable>
  );
}
