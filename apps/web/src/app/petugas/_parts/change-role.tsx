"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { edge, type RoleRow, type Staff, type StaffListed } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { RoleOptions } from "./add-staff";
import type { NoticeText } from "@/components/notice";

interface ChangeRoleProps {
  staff: StaffListed;
  roles: RoleRow[];
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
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
      submitLabel={saving ? t("saving") : t("saveRole")}
      canSubmit={role !== props.staff.role}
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
    </FormDialog>
  );
}
