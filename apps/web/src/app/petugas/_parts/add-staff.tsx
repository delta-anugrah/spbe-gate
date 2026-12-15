"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { edge, type RoleRow, type Staff, type StaffRole } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { PIN_MIN } from "./staff-actions";
import type { NoticeText } from "@/components/notice";

const NAME_MIN = 3; // the edge's rules too (server/staff-admin.ts)

interface AddStaffProps {
  roles: RoleRow[]; // what the signed-in staff may hand out; the server still refuses a role above it
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
}

/** A role choice per role, by its name. */
export function RoleOptions({ roles }: { roles: RoleRow[] }) {
  return roles.map((r) => (
    <option key={r.code} value={r.code}>
      {r.name}
    </option>
  ));
}

/** The form's state and its save. */
function useStaffForm({ onSaved, onError }: AddStaffProps) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<StaffRole>("GATE_KEEPER");
  const [pin, setPin] = useState("");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const staff = await edge.createStaff({ name, role, pin });
      await onSaved(staff);
    });
  return { name, setName, role, setRole, pin, setPin, saving, save };
}

/** A new staff with one of the roles; the edge gives the code from the role's prefix, the PIN is told to the staff in person. */
export function AddStaff(props: AddStaffProps) {
  const t = useTranslations("staffPage");
  const f = useStaffForm(props);
  const ready = f.name.trim().length >= NAME_MIN && f.pin.length >= PIN_MIN;
  return (
    <FormDialog
      title={t("formTitle")}
      hint={t("formHint")}
      notice={props.notice}
      saving={f.saving}
      submitLabel={f.saving ? t("saving") : t("save")}
      canSubmit={ready}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <TextInput
        name="name"
        aria-label={t("name")}
        placeholder={t("name")}
        value={f.name}
        onValue={f.setName}
        required
      />
      <select
        name="role"
        autoComplete="off"
        aria-label={t("role")}
        value={f.role}
        onChange={(e) => f.setRole(e.target.value)}
      >
        <RoleOptions roles={props.roles} />
      </select>
      <input
        type="password"
        name="pin"
        inputMode="numeric"
        autoComplete="off"
        aria-label={t("pin")}
        placeholder={t("pin")}
        value={f.pin}
        onChange={(e) => f.setPin(e.target.value)}
        required
      />
    </FormDialog>
  );
}
