"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { RoleRow as Role } from "@/lib/api";
import { useTable } from "@/lib/use-table";

import { type RoleActions, useRoleActions } from "./role-actions";
import type { NoticeText } from "@/components/notice";

const COLUMNS = ["name", "prefix", "kind", "staff"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (r: Role) => string | number> = {
  name: (r) => r.name,
  prefix: (r) => r.codePrefix,
  kind: (r) => (r.builtIn ? 0 : 1),
  staff: (r) => r.staffCount,
};

function RoleRow({ r, actions }: { r: Role; actions: RoleActions }) {
  const t = useTranslations("rolesPage");
  const idle = actions.busy === null;
  // a built-in role is never deleted; the server refuses one still held, and says by how many
  const items: MenuItem[] = [
    { label: t("rename"), icon: "edit", onSelect: () => void actions.rename(r) },
  ];
  if (!r.builtIn)
    items.push({
      label: t("remove"),
      icon: "trash",
      danger: true,
      onSelect: () => void actions.remove(r),
    });
  return (
    <tr>
      <td>
        <strong>{r.name}</strong>
      </td>
      <td>
        <span className="epc">{r.codePrefix}</span>
      </td>
      <td>{t(r.builtIn ? "builtIn" : "made")}</td>
      <td>{r.staffCount}</td>
      <td className="actions">
        <RowMenu name={r.name} disabled={!idle} items={items} />
      </td>
    </tr>
  );
}

interface RoleListProps {
  roles: Role[];
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
}

/** Every role, built-in first, with how many accounts hold it. */
export function RoleList({ roles, reload, onNotice, onAdd }: RoleListProps) {
  const t = useTranslations("rolesPage");
  const actions = useRoleActions(reload, onNotice);
  const table = useTable(roles, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [r.name, r.codePrefix].join(" "),
  });
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: roles.length })}
        table={table}
        empty={null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((r) => (
          <RoleRow key={r.code} r={r} actions={actions} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
