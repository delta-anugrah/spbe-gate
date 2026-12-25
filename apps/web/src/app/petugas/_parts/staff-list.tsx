"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { StaffListed } from "@/lib/api";
import { useTable } from "@/lib/use-table";

import { type StaffActions, useStaffActions } from "./staff-actions";
import type { NoticeText } from "@/components/notice";

const COLUMNS = ["code", "name", "role"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (s: StaffListed) => string> = {
  code: (s) => s.code,
  name: (s) => s.name,
  role: (s) => s.roleName,
};

interface RowProps {
  s: StaffListed;
  actions: StaffActions;
  isDeveloper: boolean;
  onChangeRole: (s: StaffListed) => void;
}

function StaffRow({ s, actions, isDeveloper, onChangeRole }: RowProps) {
  const t = useTranslations("staffPage");
  const idle = actions.busy === null;
  // another's PIN, switch-off and role are a Developer's alone (the server refuses the rest); one's own PIN is on Akun
  const items: MenuItem[] = isDeveloper
    ? [
        { label: t("changePin"), icon: "key", onSelect: () => void actions.changePin(s) },
        {
          label: t("deactivate"),
          icon: "ban",
          danger: true,
          onSelect: () => void actions.deactivate(s),
        },
        { label: t("changeRole"), icon: "edit", onSelect: () => onChangeRole(s) },
      ]
    : [];
  return (
    <tr>
      <td>
        <span className="epc">{s.code}</span>
      </td>
      <td>
        <strong>{s.name}</strong>
      </td>
      <td>{s.roleName}</td>
      <td className="actions">
        {items.length > 0 && <RowMenu name={s.name} disabled={!idle} items={items} />}
      </td>
    </tr>
  );
}

interface StaffListProps {
  staff: StaffListed[];
  isDeveloper: boolean;
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onChangeRole: (s: StaffListed) => void;
  onAdd: () => void;
}

/** The staff in service, by role; never empty, the signed-in staff is one. */
export function StaffList({
  staff,
  isDeveloper,
  reload,
  onNotice,
  onChangeRole,
  onAdd,
}: StaffListProps) {
  const t = useTranslations("staffPage");
  const actions = useStaffActions(reload, onNotice);
  const table = useTable(staff, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (s) => [s.code, s.name, s.roleName].join(" "),
  });
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: staff.length })}
        table={table}
        empty={null}
        add={{ label: t("formTitle"), onClick: onAdd }}
      >
        {table.rows.map((s) => (
          <StaffRow
            key={s.id}
            s={s}
            actions={actions}
            isDeveloper={isDeveloper}
            onChangeRole={onChangeRole}
          />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
