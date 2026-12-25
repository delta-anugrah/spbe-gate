"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import { DataTable } from "@/components/data-table";
import type { Visit } from "@/lib/api";
import { timeOf } from "@/lib/format";
import { useTable } from "@/lib/use-table";

import { progressOf } from "./progress";

const COLUMNS = ["plate", "flow", "company", "document", "inAt", "status"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (v: Visit) => string> = {
  plate: (v) => v.plate,
  flow: (v) => v.flow,
  company: (v) => v.company,
  document: (v) => v.document ?? "",
  inAt: (v) => v.gate_in_at,
  status: (v) => progressOf(v).key,
};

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
      <td className="actions">
        <button onClick={() => onChoose(v.id)}>
          <ButtonIcon name={p.done ? "view" : "edit"} />
          {p.done ? t("view") : fill}
        </button>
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
  const flows = useTranslations("flow");
  const table = useTable(visits, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (v) => [v.plate, flows(v.flow), v.company, v.document ?? ""].join(" "),
  });
  return (
    <DataTable
      title={t("inside")}
      count={t("count", { count: visits.length })}
      table={table}
      empty={visits.length === 0 ? t("none") : null}
      tools={
        <button onClick={onReload}>
          <ButtonIcon name="refresh" />
          {t("reload")}
        </button>
      }
    >
      {table.rows.map((v) => (
        <VisitRow key={v.id} v={v} onChoose={onChoose} />
      ))}
    </DataTable>
  );
}
