"use client";

import { useTranslations } from "next-intl";

import type { Staff } from "@/lib/api";

import { type StaffActions, useStaffActions } from "./staff-actions";

function StaffCard({ s, actions }: { s: Staff; actions: StaffActions }) {
  const t = useTranslations("staffPage");
  const roles = useTranslations("staffRole");
  const idle = actions.busy === null;
  return (
    <div className="vehicle">
      <span className="epc">{s.code}</span>
      <div className="who">
        <strong>{s.name}</strong>
        <span>{roles(s.role)}</span>
      </div>
      <div className="acts">
        <button disabled={!idle} onClick={() => void actions.changePin(s)}>
          {t("changePin")}
        </button>
        <button className="danger" disabled={!idle} onClick={() => void actions.deactivate(s)}>
          {t("deactivate")}
        </button>
      </div>
    </div>
  );
}

interface StaffListProps {
  staff: Staff[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}

/** The staff in service, supervisors first. */
export function StaffList({ staff, reload, onNotice }: StaffListProps) {
  const t = useTranslations("staffPage");
  const actions = useStaffActions(reload, onNotice);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("listTitle")}</h2>
        <span className="muted">{t("count", { count: staff.length })}</span>
      </div>
      <div className="crews">
        {staff.map((s) => (
          <StaffCard key={s.id} s={s} actions={actions} />
        ))}
      </div>
      {actions.modal}
    </section>
  );
}
