"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { edge, type RoleRow, type Staff, type StaffListed } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { RoleOptions } from "./add-staff";

interface ChangeRoleProps {
  staff: StaffListed;
  roles: RoleRow[];
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: string | null;
  onClose: () => void;
}

/** Another role for an account (Developer only); also how its accounts leave a role before the role is deleted. */
export function ChangeRole(props: ChangeRoleProps) {
  const t = useTranslations("staffPage");
  const [role, setRole] = useState(props.staff.role);
  const { saving, submit } = useSubmit(props.onError);
  const save = () =>
    submit(async () => {
      await props.onSaved(await edge.changeStaffRole(props.staff.id, role));
    });
  return (
    <FormDialog
      title={t("roleTitle", { name: props.staff.name })}
      hint={t("roleHint")}
      notice={props.notice}
      saving={saving}
      onSubmit={() => void save()}
      onClose={props.onClose}
    >
      <select
        name="role"
        autoComplete="off"
        aria-label={t("role")}
        value={role}
        onChange={(e) => setRole(e.target.value)}
      >
        <RoleOptions roles={props.roles} />
      </select>
      <button type="submit" className="primary" disabled={role === props.staff.role}>
        {saving ? t("saving") : t("saveRole")}
      </button>
    </FormDialog>
  );
}
