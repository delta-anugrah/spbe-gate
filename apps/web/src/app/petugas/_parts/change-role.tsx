"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { edge, type RoleRow, type Staff, type StaffListed } from "@/lib/api";
import { sop } from "@/lib/sop";
import { useSubmit } from "@/lib/use-submit";

import { roleOptions } from "./add-staff";
import type { NoticeText } from "@/components/notice";
import { Select } from "@/components/inputs";

interface ChangeRoleProps {
  staff: StaffListed;
  roles: RoleRow[];
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
}

// the SOP-OPS-002 roles one person may hold on top of its own (server/sop.ts EXTRA_ROLES)
export const EXTRA_ROLES = [
  "GATE_KEEPER",
  "KEPALA_REGU",
  "SITE_SUPERVISOR",
  "PETUGAS_ADMINISTRASI",
] as const;

function ExtraRoles(props: { value: string[]; onChange: (v: string[]) => void }) {
  const t = useTranslations("staffPage");
  return (
    <fieldset className="field">
      <legend className="label">{t("extraRoles")}</legend>
      {EXTRA_ROLES.map((code) => (
        <label key={code} className="check">
          <input
            type="checkbox"
            name={code}
            checked={props.value.includes(code)}
            onChange={(e) =>
              props.onChange(
                e.target.checked ? [...props.value, code] : props.value.filter((r) => r !== code),
              )
            }
          />
          <span>{t(`extraRole.${code}`)}</span>
        </label>
      ))}
    </fieldset>
  );
}

const same = (a: string[], b: string[]): boolean => [...a].sort().join() === [...b].sort().join();

/** Another role for an account and the extra roles it also holds (Developer only); also how its accounts leave a role before the role is deleted. */
export function ChangeRole(props: ChangeRoleProps) {
  const t = useTranslations("staffPage");
  const [role, setRole] = useState(props.staff.role);
  const before = props.staff.extraRoles ?? [];
  const [extra, setExtra] = useState(before);
  const { saving, submit } = useSubmit(props.onError);
  const save = () =>
    submit(async () => {
      if (!same(extra, before)) await sop.setExtraRoles(props.staff.id, extra);
      const staff =
        role === props.staff.role ? props.staff : await edge.changeStaffRole(props.staff.id, role);
      await props.onSaved(staff);
    });
  return (
    <FormDialog
      title={t("roleTitle", { name: props.staff.name })}
      hint={t("roleHint")}
      notice={props.notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("saveRole")}
      canSubmit={role !== props.staff.role || !same(extra, before)}
      onSubmit={() => void save()}
      onClose={props.onClose}
    >
      <Select name="role" aria-label={t("role")} value={role} onValue={(v) => setRole(v)}>
        {roleOptions(props.roles)}
      </Select>
      <ExtraRoles value={extra} onChange={setExtra} />
    </FormDialog>
  );
}
