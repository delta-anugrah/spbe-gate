"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { Select, TextInput } from "@/components/inputs";
import { PinInput } from "@/components/pin-input";
import { edge, type RoleRow, type Staff, type StaffRole } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { PIN_MIN } from "./staff-actions";
import type { NoticeText } from "@/components/notice";

const NAME_MIN = 3; // the edge's rules too (server/staff-admin.ts)
const STAFF_CODE = /^(?=.{2,20}$)[A-Z0-9]+(-[A-Z0-9]+)*$/; // server/staff-admin.ts's rule

interface AddStaffProps {
  roles: RoleRow[]; // what the signed-in staff may hand out; the server still refuses a role above it
  onSaved: (s: Staff) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
}

/** A role choice per role, by its name: plain <option>s, which Select reads. */
export function roleOptions(roles: RoleRow[]) {
  return roles.map((r) => (
    <option key={r.code} value={r.code}>
      {r.name}
    </option>
  ));
}

/** The form's state and its save. */
function useStaffForm({ onSaved, onError }: AddStaffProps) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<StaffRole>("GATE_KEEPER");
  const [pin, setPin] = useState("");
  const [pinAgain, setPinAgain] = useState("");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const typed = code.trim().toUpperCase();
      const staff = await edge.createStaff({ name, role, pin, ...(typed ? { code: typed } : {}) });
      await onSaved(staff);
    });
  return {
    code,
    setCode,
    codeOk: code.trim() === "" || STAFF_CODE.test(code.trim().toUpperCase()),
    name,
    setName,
    role,
    setRole,
    pin,
    setPin,
    pinAgain,
    setPinAgain,
    saving,
    save,
  };
}

/** The staff code, typed by hand; empty: the server gives the next one of the role's prefix. */
function CodeField(props: { value: string; onValue: (v: string) => void; bad: boolean }) {
  const t = useTranslations("staffPage");
  return (
    <TextInput
      name="code"
      aria-label={t("code")}
      placeholder={t("code")}
      autoCapitalize="characters"
      autoComplete="off"
      aria-invalid={props.bad || undefined}
      value={props.value}
      onValue={props.onValue}
    />
  );
}

/** A new staff with one of the roles; its code typed, or left empty for the next one of the role's prefix; the PIN is told to the staff in person. */
export function AddStaff(props: AddStaffProps) {
  const t = useTranslations("staffPage");
  const f = useStaffForm(props);
  const ready =
    f.codeOk && f.name.trim().length >= NAME_MIN && f.pin.length >= PIN_MIN && f.pin === f.pinAgain;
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
      <CodeField value={f.code} onValue={f.setCode} bad={!f.codeOk} />
      <TextInput
        name="name"
        aria-label={t("name")}
        placeholder={t("name")}
        value={f.name}
        onValue={f.setName}
        required
      />
      <Select name="role" aria-label={t("role")} value={f.role} onValue={(v) => f.setRole(v)}>
        {roleOptions(props.roles)}
      </Select>
      <PinInput
        name="pin"
        autoComplete="off"
        aria-label={t("pin")}
        placeholder={t("pin")}
        value={f.pin}
        onChange={(e) => f.setPin(e.target.value)}
        required
      />
      <PinInput
        name="pinAgain"
        autoComplete="off"
        aria-label={t("pinAgain")}
        placeholder={t("pinAgain")}
        value={f.pinAgain}
        onChange={(e) => f.setPinAgain(e.target.value)}
        required
      />
      {f.pinAgain !== "" && f.pinAgain !== f.pin && <p className="tag warn">{t("pinMismatch")}</p>}
    </FormDialog>
  );
}
