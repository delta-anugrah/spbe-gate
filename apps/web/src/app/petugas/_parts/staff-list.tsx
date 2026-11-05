"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import type { Staff } from "@/lib/api";

import { type StaffActions, useStaffActions } from "./staff-actions";

const COLUMNS = ["code", "name", "role"] as const;

function StaffRow({ s, actions }: { s: Staff; actions: StaffActions }) {
  const t = useTranslations("staffPage");
  const roles = useTranslations("staffRole");
  const idle = actions.busy === null;
  return (
    <tr>
      <td>
        <span className="epc">{s.code}</span>
      </td>
      <td>
        <strong>{s.name}</strong>
      </td>
      <td>{roles(s.role)}</td>
      <td>
        <div className="acts">
          <button disabled={!idle} onClick={() => void actions.changePin(s)}>
            {t("changePin")}
          </button>
          <button className="danger" disabled={!idle} onClick={() => void actions.deactivate(s)}>
            {t("deactivate")}
          </button>
        </div>
      </td>
    </tr>
  );
}

interface StaffListProps {
  staff: Staff[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onAdd: () => void;
}

/** The staff in service, supervisors first; never empty, the signed-in supervisor is one. */
export function StaffList({ staff, reload, onNotice, onAdd }: StaffListProps) {
  const t = useTranslations("staffPage");
  const actions = useStaffActions(reload, onNotice);
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: staff.length })}
        columns={COLUMNS.map((c) => t(`col.${c}`))}
        empty={null}
        add={{ label: t("formTitle"), onClick: onAdd }}
      >
        {staff.map((s) => (
          <StaffRow key={s.id} s={s} actions={actions} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
