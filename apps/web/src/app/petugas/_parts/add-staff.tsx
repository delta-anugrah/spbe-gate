"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { edge, type Staff, type StaffRole } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { PIN_MIN } from "./staff-actions";

const NAME_MIN = 3; // the edge's rules too (server/staff-admin.ts)

interface AddStaffProps {
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: string | null;
  onClose: () => void;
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

/** A new gate keeper or supervisor; the edge gives the code, the PIN is told to the staff in person. */
export function AddStaff(props: AddStaffProps) {
  const t = useTranslations("staffPage");
  const roles = useTranslations("staffRole");
  const f = useStaffForm(props);
  const ready = f.name.trim().length >= NAME_MIN && f.pin.length >= PIN_MIN;
  return (
    <FormDialog
      title={t("formTitle")}
      hint={t("formHint")}
      notice={props.notice}
      saving={f.saving}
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
        onChange={(e) => f.setRole(e.target.value as StaffRole)}
      >
        <option value="GATE_KEEPER">{roles("GATE_KEEPER")}</option>
        <option value="SITE_SUPERVISOR">{roles("SITE_SUPERVISOR")}</option>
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
      <button type="submit" className="primary" disabled={!ready}>
        {f.saving ? t("saving") : t("save")}
      </button>
    </FormDialog>
  );
}
