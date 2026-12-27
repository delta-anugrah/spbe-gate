"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { DataTable } from "@/components/data-table";
import { RowMenu } from "@/components/row-menu";
import type { Company } from "@/lib/api";
import { dayTimeOf } from "@/lib/format";
import { useSwitches } from "@/lib/use-switches";
import { rowOpen } from "@/lib/row-open";
import { useTable } from "@/lib/use-table";

import { type CompanyActions, useCompanyActions } from "./company-actions";
import { CompanyDetail } from "./company-detail";
import type { NoticeText } from "@/components/notice";

const COLUMNS = ["code", "name", "kind", "vehicles", "crews", "documents", "created"] as const;
const NO_DOCS = COLUMNS.filter((c) => c !== "documents"); // the document check is off (Setelan Gate)

const VALUE: Record<(typeof COLUMNS)[number], (c: Company) => string | number> = {
  code: (c) => c.code,
  name: (c) => c.name,
  kind: (c) => c.kind,
  vehicles: (c) => c.vehicles,
  crews: (c) => c.crews,
  documents: (c) => c.documents,
  created: (c) => c.created_at,
};

interface RowProps {
  c: Company;
  docs: boolean;
  actions: CompanyActions;
  onOpen: () => void;
}

function CompanyRow({ c, docs, actions, onOpen }: RowProps) {
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const idle = actions.busy === null;
  return (
    <tr {...rowOpen(onOpen)}>
      <td>
        <span className="epc">{c.code}</span>
      </td>
      <td>
        <strong>{c.name}</strong>
      </td>
      <td>{kinds(c.kind)}</td>
      <td>{c.vehicles}</td>
      <td>{c.crews}</td>
      {docs && <td>{c.documents}</td>}
      <td className="nowrap">{dayTimeOf(c.created_at)}</td>
      <td className="actions">
        <RowMenu
          name={c.name}
          disabled={!idle}
          items={[
            { label: t("rename"), icon: "edit", onSelect: () => void actions.rename(c) },
            {
              label: t("remove"),
              icon: "trash",
              danger: true,
              onSelect: () => void actions.remove(c),
            },
          ]}
        />
      </td>
    </tr>
  );
}

interface CompanyListProps {
  companies: Company[];
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
}

/** The registered transporters and agents, with what still belongs to each. */
export function CompanyList({ companies, reload, onNotice, onAdd }: CompanyListProps) {
  const t = useTranslations("companies");
  const docs = useSwitches()?.doc_check === true;
  const kinds = useTranslations("companyKind");
  const actions = useCompanyActions(reload, onNotice);
  const [opened, setOpened] = useState<Company | null>(null);
  const close = useCallback(() => setOpened(null), []);
  const table = useTable(companies, {
    columns: docs ? COLUMNS : NO_DOCS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (c) => [c.code, c.name, kinds(c.kind)].join(" "),
  });
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: companies.length })}
        table={table}
        empty={companies.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((c) => (
          <CompanyRow key={c.id} c={c} docs={docs} actions={actions} onOpen={() => setOpened(c)} />
        ))}
      </DataTable>
      {actions.modal}
      {opened && <CompanyDetail company={opened} onNotice={onNotice} onClose={close} />}
    </>
  );
}
