"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { RowMenu } from "@/components/row-menu";
import type { Company } from "@/lib/api";

import { type CompanyActions, useCompanyActions } from "./company-actions";

const COLUMNS = ["code", "name", "kind", "vehicles", "crews", "documents"] as const;

function CompanyRow({ c, actions }: { c: Company; actions: CompanyActions }) {
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const idle = actions.busy === null;
  return (
    <tr>
      <td>
        <span className="epc">{c.code}</span>
      </td>
      <td>
        <strong>{c.name}</strong>
      </td>
      <td>{kinds(c.kind)}</td>
      <td>{c.vehicles}</td>
      <td>{c.crews}</td>
      <td>{c.documents}</td>
      <td className="actions">
        <RowMenu
          name={c.name}
          disabled={!idle}
          items={[
            { label: t("rename"), onSelect: () => void actions.rename(c) },
            { label: t("remove"), danger: true, onSelect: () => void actions.remove(c) },
          ]}
        />
      </td>
    </tr>
  );
}

interface CompanyListProps {
  companies: Company[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onAdd: () => void;
}

/** The registered transporters and agents, with what still belongs to each. */
export function CompanyList({ companies, reload, onNotice, onAdd }: CompanyListProps) {
  const t = useTranslations("companies");
  const actions = useCompanyActions(reload, onNotice);
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: companies.length })}
        columns={COLUMNS.map((c) => t(`col.${c}`))}
        empty={companies.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {companies.map((c) => (
          <CompanyRow key={c.id} c={c} actions={actions} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
